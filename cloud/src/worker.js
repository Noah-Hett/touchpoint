// taplink cloud relay (Cloudflare Worker + one Durable Object).
//
//   /device?token=DEVICE_TOKEN   WebSocket for the ESP32-C3 (one at a time; a new one replaces the old)
//   /view?token=VIEW_TOKEN       WebSocket for viewers (the board page, taplink.py --radio cloud)
//   everything else              static files in ../public (the board page)
//
// Protocol: the same text lines as the UDP link (esp/src/main.cpp). Device -> viewers: every line except
// the device's own heartbeat "H". Viewers -> device: only lines matching ALLOWED (ping, generator, status,
// and a short B,<word> for the Bela). The Room also tells viewers "O,1" / "O,0" when the device comes and
// goes, and drops a device that has sent nothing for DEVICE_TIMEOUT_MS (it sends "H" every 3 s), so a C3
// that loses power or Wi-Fi shows as offline within about 10 s.
//
// Uses the hibernation WebSocket API: while nothing is sent the Room is evicted from memory and costs nothing.
import { DurableObject } from "cloudflare:workers";

const DEVICE_TIMEOUT_MS = 10000;
const CHECK_MS = 2500;
const ALLOWED = [/^P,\d{1,9}$/, /^G,\d{1,4}(\.\d+)?,\d{1,6}$/, /^S$/, /^B,[a-z0-9 _.-]{1,40}$/];

function sameSecret(a, b) {
	// constant-time compare, so the token can't be guessed byte by byte from response times
	if (typeof a !== "string" || typeof b !== "string" || !b) return false;
	const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
	if (x.length !== y.length) return false;
	let d = 0;
	for (let i = 0; i < x.length; i++) d |= x[i] ^ y[i];
	return d === 0;
}

export default {
	async fetch(request, env) {
		const url = new URL(request.url);
		if (url.pathname !== "/device" && url.pathname !== "/view")
			return new Response("Not found", { status: 404 });
		if (request.headers.get("Upgrade") !== "websocket")
			return new Response("Expected a WebSocket", { status: 426 });
		const token = url.searchParams.get("token");
		const role = url.pathname === "/device" ? "device" : "viewer";
		const ok = role === "device" ? sameSecret(token, env.DEVICE_TOKEN) : sameSecret(token, env.VIEW_TOKEN);
		if (!ok)
			return new Response("Forbidden", { status: 403 });
		const room = env.ROOM.get(env.ROOM.idFromName("board"));
		return room.fetch(new Request(request.url, { headers: { Upgrade: "websocket", "X-Role": role } }));
	},
};

export class Room extends DurableObject {
	// Device sockets the Room has closed stay in getWebSockets() until the other end answers the close, which a
	// C3 that lost power never does (seen 9 Dec, C3 test). So every device check goes through live(), and a
	// socket is marked closed in its attachment when the Room closes it.
	live() {
		return this.ctx.getWebSockets("device").filter((d) => {
			const a = d.deserializeAttachment() || {};
			return !a.closed && d.readyState === 1;
		});
	}

	drop(d, code, reason) {
		const a = d.deserializeAttachment() || {};
		d.serializeAttachment({ ...a, closed: true });
		try { d.close(code, reason); } catch (e) { /* already closing */ }
	}

	async fetch(request) {
		const role = request.headers.get("X-Role");
		const [client, server] = Object.values(new WebSocketPair());
		if (role === "device") {
			for (const old of this.live())
				this.drop(old, 4000, "replaced by a new device connection");
			this.ctx.acceptWebSocket(server, ["device"]);
			server.serializeAttachment({ last: Date.now() });
			this.broadcast("O,1");
			await this.ctx.storage.setAlarm(Date.now() + CHECK_MS);
		} else {
			this.ctx.acceptWebSocket(server, ["viewer"]);
			server.send(this.live().length ? "O,1" : "O,0");
		}
		return new Response(null, { status: 101, webSocket: client });
	}

	broadcast(text) {
		for (const v of this.ctx.getWebSockets("viewer")) {
			try { v.send(text); } catch (e) { /* closing; ignore */ }
		}
	}

	async webSocketMessage(ws, message) {
		if (typeof message !== "string") return;
		const isDevice = this.ctx.getTags(ws).includes("device");
		if (isDevice) {
			const a = ws.deserializeAttachment() || {};
			if (a.closed) return;				// a replaced or timed-out connection: ignore
			ws.serializeAttachment({ ...a, last: Date.now() });
			const out = message.split("\n").filter((l) => l && l !== "H" && !l.startsWith("#"));
			if (out.length) this.broadcast(out.join("\n"));
			return;
		}
		const device = this.live()[0];
		for (const line of message.split("\n")) {
			const l = line.trim();
			if (!l || l === "H") continue;			// viewers' keepalive (the UDP protocol's hello)
			if (!ALLOWED.some((re) => re.test(l))) {
				ws.send(`E,not allowed: ${l.slice(0, 40)}`);
				continue;
			}
			if (device) device.send(l + "\n");
			else ws.send("E,device offline");
		}
	}

	async webSocketClose(ws) {
		if (!this.ctx.getTags(ws).includes("device")) return;
		const a = ws.deserializeAttachment() || {};
		if (a.closed) return;					// the Room closed it and has already said so
		ws.serializeAttachment({ ...a, closed: true });
		if (this.live().length === 0) this.broadcast("O,0");
	}

	async webSocketError(ws) {
		await this.webSocketClose(ws);
	}

	async alarm() {
		const now = Date.now();
		let dropped = false;
		for (const d of this.live()) {
			if (now - ((d.deserializeAttachment() || {}).last || 0) > DEVICE_TIMEOUT_MS) {
				this.drop(d, 4001, "no heartbeat");
				dropped = true;
			}
		}
		if (dropped && this.live().length === 0) this.broadcast("O,0");
		if (this.live().length) await this.ctx.storage.setAlarm(now + CHECK_MS);
	}
}
