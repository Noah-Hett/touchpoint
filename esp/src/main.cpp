// taplink: ESP32-C3 Super Mini that gives the Bela a wireless link to a computer: a two-way line bridge
// over Wi-Fi (UDP, the chosen radio, decision 36), BLE (Nordic UART service), or the internet (a TLS
// WebSocket to the Cloudflare relay in cloud/, which passes lines on to browsers), chosen at build time.
//
// USB serial (the Bela, /dev/ttyACM0 on the board): every line from the Bela is forwarded to the computer
// unchanged; lines starting with '#' are not. The C3 writes its own '#' log lines back on USB, and passes
// down to the Bela whatever the computer sends as B,<text>.
//
// Radio protocol, one line per packet / notification:
//   C3 -> host   T,<seq>,<x>,<y>,<score>,<sure>,<src>    tap event (src: b = Bela, g = generator below)
//                Q,<id>                                  reply to a ping
//                S,<radio>,<uptime ms>,<lines from Bela>,<sent>,<send failed>,<no client>,<rssi>,<BLE interval ms>,
//                  <lines to Bela>
//   C3 -> relay  H                                       (cloud) heartbeat every 3 s; the relay shows the
//                                                        board offline after 10 s without one
//   host -> C3   H                                       hello / keepalive (Wi-Fi: the sender becomes the client;
//                                                        it stays the client while it sends something every < 10 s)
//                B,<text>                                <text> is written to the Bela as one line
//                P,<id>                                  ping; answered at once with Q,<id>
//                G,<hz>,<n>                              send n fake taps at hz (n = 0 stops)
//                S                                       status
// The generator lets the radio be tested without the Bela (bench test 1) and keeps it busy during
// the noise test.
#include <Arduino.h>

#if defined(TAPLINK_WIFI) + defined(TAPLINK_BLE) + defined(TAPLINK_CLOUD) != 1
#error "build with exactly one of TAPLINK_WIFI, TAPLINK_BLE or TAPLINK_CLOUD (see platformio.ini)"
#endif

static const int kLed = 8;			// Super Mini blue LED, active low: on while a client is connected
static const size_t kMaxLine = 96;

static uint32_t gFromBela = 0, gToBela = 0, gSent = 0, gSendFail = 0, gNoClient = 0;

// Commands arrive in radio callbacks (BLE runs them in its own task); handle them in loop().
struct Cmd { char s[kMaxLine]; };
static QueueHandle_t gCmds;

static void queueCommand(const char* s, size_t len)
{
	Cmd c;
	len = len < sizeof(c.s) - 1 ? len : sizeof(c.s) - 1;
	memcpy(c.s, s, len);
	c.s[len] = 0;
	xQueueSend(gCmds, &c, 0);
}

// ---------------------------------------------------------------- transports
// linkSetup(), linkLoop(), linkReady(), linkSend(line, len) (line ends in '\n'), linkRssi()

#ifdef TAPLINK_WIFI
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESPmDNS.h>
#include "secrets.h"
static const char* kRadio = "wifi";
static const uint16_t kPort = 4210;
static WiFiUDP gUdp;
static IPAddress gClientIp;
static uint16_t gClientPort = 0;
static uint32_t gClientHeardMs = 0;
static const uint32_t kClientTimeoutMs = 10000;	// forget a client that has sent nothing for this long
static bool gMdns = false;
static bool gWasConnected = false;

static void linkSetup()
{
	WiFi.mode(WIFI_STA);
#ifndef TAPLINK_WIFI_SLEEP
	WiFi.setSleep(false);
#endif
	WiFi.begin(TAPLINK_SSID, TAPLINK_PASS);
#ifdef TAPLINK_WIFI_TXPOWER
	WiFi.setTxPower(TAPLINK_WIFI_TXPOWER);
#endif
	gUdp.begin(kPort);
}

static void linkLoop()
{
	bool connected = WiFi.status() == WL_CONNECTED;
	if(connected && !gWasConnected) {	// (re)joined the network
		if(!gMdns) {
			gMdns = MDNS.begin("taplink");
			if(gMdns)
				MDNS.addService("taplink", "udp", kPort);
		}
		Serial.printf("# taplink wifi: %s, udp %u, taplink.local\n", WiFi.localIP().toString().c_str(), kPort);
	} else if(!connected && gWasConnected)
		Serial.println("# taplink wifi: lost the network, reconnecting");
	gWasConnected = connected;
	int n;
	while((n = gUdp.parsePacket()) > 0) {
		char buf[kMaxLine];
		int len = gUdp.read(buf, sizeof(buf));
		if(len <= 0)
			continue;
		bool isNew = gUdp.remoteIP() != gClientIp || gUdp.remotePort() != gClientPort;
		gClientIp = gUdp.remoteIP();
		gClientPort = gUdp.remotePort();
		gClientHeardMs = millis();
		if(isNew) {
			// Send something at once so the client's address is resolved before real data: R1 lost the
			// two packets sent while that was pending. The receiver ignores '#' lines.
			gUdp.beginPacket(gClientIp, gClientPort);
			gUdp.write((const uint8_t*)"#hello\n", 7);
			gUdp.endPacket();
		}
		queueCommand(buf, len);
	}
	if(gClientPort && millis() - gClientHeardMs > kClientTimeoutMs) {
		gClientPort = 0;
		Serial.println("# taplink wifi: client timed out");
	}
}

static bool linkReady() { return WiFi.status() == WL_CONNECTED && gClientPort != 0; }
static int linkRssi() { return WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0; }
static float linkIntervalMs() { return 0; }

static bool linkSend(const char* line, size_t len)
{
	if(!gUdp.beginPacket(gClientIp, gClientPort))
		return false;
	gUdp.write((const uint8_t*)line, len);
	return gUdp.endPacket() == 1;
}
#endif

#ifdef TAPLINK_BLE
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLE2902.h>
static const char* kRadio = "ble";
// Nordic UART service: the host writes commands to RX and subscribes to TX
static const char* kSvc = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E";
static const char* kRx = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E";
static const char* kTx = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E";
static BLECharacteristic* gTx = nullptr;
static BLE2902* gTxCccd = nullptr;
static volatile bool gConnected = false;
static volatile uint16_t gIntervalUnits = 0;	// connection interval granted by the central, 1.25 ms units

class ServerCb : public BLEServerCallbacks {
	// Core 3.3 builds the BLE library on NimBLE for the C3.
	void onConnect(BLEServer* s, ble_gap_conn_desc* desc) override
	{
		gConnected = true;
		gIntervalUnits = desc->conn_itvl;
#ifdef TAPLINK_BLE_INTERVAL
		// Ask the central for a fixed connection interval (units of 1.25 ms). Apple accepts
		// min == max == 15 ms (12); the central picks its own otherwise.
		s->requestConnParams(desc->conn_handle, TAPLINK_BLE_INTERVAL, TAPLINK_BLE_INTERVAL, 0, 400);
#endif
	}
	void onConnParamsUpdate(uint16_t, uint16_t interval, uint16_t, uint16_t, uint8_t status) override
	{
		if(status == 0)
			gIntervalUnits = interval;
	}
	void onDisconnect(BLEServer*) override
	{
		gConnected = false;
		BLEDevice::startAdvertising();
	}
};

class RxCb : public BLECharacteristicCallbacks {
	void onWrite(BLECharacteristic* c) override
	{
		auto v = c->getValue();		// std::string in core 2.x, String in 3.x
		queueCommand(v.c_str(), v.length());
	}
};

static void linkSetup()
{
	BLEDevice::init("taplink");
	BLEDevice::setMTU(185);
	BLEServer* server = BLEDevice::createServer();
	server->setCallbacks(new ServerCb());
	BLEService* svc = server->createService(kSvc);
	gTx = svc->createCharacteristic(kTx, BLECharacteristic::PROPERTY_NOTIFY);
	gTxCccd = new BLE2902();
	gTx->addDescriptor(gTxCccd);
	BLECharacteristic* rx = svc->createCharacteristic(kRx,
		BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR);
	rx->setCallbacks(new RxCb());
	svc->start();
	BLEAdvertising* adv = BLEDevice::getAdvertising();
	adv->addServiceUUID(kSvc);
	adv->setScanResponse(true);
	BLEDevice::startAdvertising();
	Serial.println("# taplink ble: advertising as \"taplink\"");
}

static void linkLoop() {}
static bool linkReady() { return gConnected && gTxCccd->getNotifications(); }
static int linkRssi() { return 0; }
static float linkIntervalMs() { return gIntervalUnits * 1.25f; }

static bool linkSend(const char* line, size_t len)
{
	gTx->setValue((uint8_t*)line, len);
	gTx->notify();		// no delivery report from the stack: the host counts gaps in seq
	return true;
}
#endif

#ifdef TAPLINK_CLOUD
#include <WiFi.h>
#include <WebSocketsClient.h>
#include "secrets.h"
static const char* kRadio = "cloud";
static WebSocketsClient gWs;
static volatile bool gWsUp = false;
static bool gWasConnected = false;
static uint32_t gBackoffMs = 1000, gLastBeatMs = 0;
static const uint32_t kBeatMs = 3000, kBackoffMaxMs = 30000;

static void wsEvent(WStype_t type, uint8_t* payload, size_t len)
{
	switch(type) {
	case WStype_CONNECTED:
		gWsUp = true;
		gBackoffMs = 1000;
		gWs.setReconnectInterval(gBackoffMs);
		Serial.printf("# taplink cloud: connected to %s\n", TAPLINK_CLOUD_HOST);
		break;
	case WStype_DISCONNECTED:
		if(gWsUp)
			Serial.println("# taplink cloud: disconnected, retrying");
		gWsUp = false;
		gWs.setReconnectInterval(gBackoffMs);	// 1, 2, 4 ... 30 s between attempts
		gBackoffMs = gBackoffMs * 2 < kBackoffMaxMs ? gBackoffMs * 2 : kBackoffMaxMs;
		break;
	case WStype_TEXT: {	// one or more command lines from a viewer, already filtered by the relay
		const char* p = (const char*)payload;
		const char* end = p + len;
		while(p < end) {
			const char* nl = (const char*)memchr(p, '\n', end - p);
			size_t n = (nl ? nl : end) - p;
			if(n)
				queueCommand(p, n);
			p += n + 1;
		}
		break;
	}
	default:
		break;
	}
}

static void linkSetup()
{
	WiFi.mode(WIFI_STA);
#ifndef TAPLINK_WIFI_SLEEP
	WiFi.setSleep(false);
#endif
	WiFi.begin(TAPLINK_SSID, TAPLINK_PASS);
#ifdef TAPLINK_WIFI_TXPOWER
	WiFi.setTxPower(TAPLINK_WIFI_TXPOWER);
#endif
	// TLS, server certificate checked against the core's root CA bundle
	gWs.beginSslWithBundle(TAPLINK_CLOUD_HOST, 443, "/device?token=" TAPLINK_DEVICE_TOKEN, nullptr, 0, "");
	gWs.onEvent(wsEvent);
	gWs.setReconnectInterval(gBackoffMs);
	gWs.enableHeartbeat(15000, 5000, 2);	// WebSocket ping; drops a dead TCP connection within ~25 s
}

static void linkLoop()
{
	bool connected = WiFi.status() == WL_CONNECTED;
	if(connected && !gWasConnected)
		Serial.printf("# taplink cloud: wifi %s\n", WiFi.localIP().toString().c_str());
	else if(!connected && gWasConnected)
		Serial.println("# taplink cloud: lost the network, reconnecting");
	gWasConnected = connected;
	if(!connected)
		return;
	gWs.loop();
	if(gWsUp && millis() - gLastBeatMs >= kBeatMs) {
		gLastBeatMs = millis();
		gWs.sendTXT("H");
	}
}

static bool linkReady() { return WiFi.status() == WL_CONNECTED && gWsUp; }
static int linkRssi() { return WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0; }
static float linkIntervalMs() { return 0; }
static bool linkSend(const char* line, size_t len) { return gWs.sendTXT((uint8_t*)line, len); }
#endif


// ---------------------------------------------------------------- forwarding

static void sendLine(const char* line, size_t len)
{
	if(!linkReady()) {
		gNoClient++;
		return;
	}
	if(linkSend(line, len))
		gSent++;
	else
		gSendFail++;
}

static int statusLine(char* buf, size_t size)
{
	return snprintf(buf, size, "S,%s,%lu,%lu,%lu,%lu,%lu,%d,%.2f,%lu\n", kRadio, (unsigned long)millis(),
		(unsigned long)gFromBela, (unsigned long)gSent, (unsigned long)gSendFail, (unsigned long)gNoClient, linkRssi(), linkIntervalMs(),
		(unsigned long)gToBela);
}

// generator of fake taps
static uint32_t gGenLeft = 0, gGenPeriodUs = 0, gGenNext = 0, gGenSeq = 0;

static void handleCommand(const char* s)
{
	char out[kMaxLine];
	int n;
	switch(s[0]) {
	case 'P':	// P,<id> -> Q,<id>
		n = snprintf(out, sizeof(out), "Q%s", s + 1);
		while(n > 0 && (out[n - 1] == '\n' || out[n - 1] == '\r'))
			n--;
		out[n++] = '\n';
		sendLine(out, n);
		break;
	case 'G': {	// G,<hz>,<n>
		float hz = 0;
		unsigned long count = 0;
		if(sscanf(s, "G,%f,%lu", &hz, &count) == 2 && hz > 0 && hz <= 1000) {
			gGenPeriodUs = (uint32_t)(1e6f / hz);
			gGenLeft = count;
			gGenSeq = 0;
			gGenNext = micros();
		} else
			gGenLeft = 0;
		break;
	}
	case 'S':
		n = statusLine(out, sizeof(out));
		sendLine(out, n);
		break;
	case 'B':	// B,<text> -> the Bela
		if(s[1] == ',') {
			size_t len = strcspn(s + 2, "\r\n");
			Serial.write((const uint8_t*)s + 2, len);
			Serial.write('\n');
			gToBela++;
		}
		break;
	default:	// 'H' and anything else: only registers the client (Wi-Fi UDP)
		break;
	}
}

static void generatorLoop()
{
	if(gGenLeft == 0 || (int32_t)(micros() - gGenNext) < 0)
		return;
	gGenNext += gGenPeriodUs;
	gGenLeft--;
	unsigned seq = gGenSeq++;
	char out[kMaxLine];
	int n = snprintf(out, sizeof(out), "T,%u,%.1f,%.1f,%.3f,1,g\n", seq, (float)((seq * 37) % 320),
		(float)((seq * 91) % 320), 0.9f);
	sendLine(out, n);
}

static char gLine[kMaxLine];
static size_t gLineLen = 0;

static void usbLoop()
{
	while(Serial.available()) {
		char c = Serial.read();
		if(c == '\r')
			continue;
		if(c != '\n') {
			if(gLineLen < kMaxLine - 1)
				gLine[gLineLen++] = c;
			continue;
		}
		if(gLineLen > 0 && gLine[0] != '#') {
			gFromBela++;
			gLine[gLineLen++] = '\n';
			sendLine(gLine, gLineLen);
		}
		gLineLen = 0;
	}
}

void setup()
{
	pinMode(kLed, OUTPUT);
	digitalWrite(kLed, HIGH);
	Serial.begin(115200);
	Serial.setTxTimeoutMs(0);	// never block if nothing reads the USB port
	gCmds = xQueueCreate(16, sizeof(Cmd));
	Serial.printf("# taplink %s starting\n", kRadio);
	linkSetup();
}

void loop()
{
	linkLoop();
	Cmd c;
	while(xQueueReceive(gCmds, &c, 0) == pdTRUE)
		handleCommand(c.s);
	usbLoop();
	generatorLoop();
	digitalWrite(kLed, linkReady() ? LOW : HIGH);

	static uint32_t lastStatus = 0;
	if(millis() - lastStatus >= 5000) {
		lastStatus = millis();
		char buf[kMaxLine];
		statusLine(buf, sizeof(buf));
		Serial.printf("# %s", buf);
	}
}
