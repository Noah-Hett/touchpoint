// 2D tap locator display (p5.js, served by Bela at http://192.168.7.2/gui).
// Buffer 0 from render.cpp: [x mm, y mm, match score, tap number, tap time s, sure (1/0)]
// Board 320 x 320 mm, origin top-left; discs at (35,35) (285,35) (285,285) (35,285).
const BOARD = 320;
// Hardware 3, seen from where you tap (top = far edge, electronics box on the left): ch 1 bottom-left, then clockwise.
// Fourth value: false would draw that disc as an outline only (all four drawn the same, at the user's request).
const DISCS = [[35, 285, '1', true], [35, 35, '2', true], [285, 35, '3', true], [285, 285, '4', true]];
const GRID = [35, 85, 135, 185, 235, 285];
const FADE = 0.8;			// each newer tap makes an earlier dot this much fainter
const FADE_MS = 10000;		// and every earlier dot fades out over 10 s
const KEEP = 30;			// 0.8^30 < 0.2 %: invisible well before it is dropped
const ROT_MS = 350;			// rotate animation
const M = 24;				// page margin (px)
const READ_W = 280;			// width kept free for the readout beside the board on wide screens
const READ_H = 80;			// height kept free for the readout under the board on narrow screens
const INK = [26, 26, 26], MUTED = [120, 118, 112], LINE = [228, 226, 221], RED = [217, 56, 30];
let lastTap = 0;
let history = [];
let lastUnsure = null;
let rot = parseInt(localStorage.getItem('tapRot') || '0');	// quarter turns clockwise, kept between visits
let rotStart = -1e9;		// millis() when the last rotation started
let rotButton;

function setup() {
	createCanvas(windowWidth, windowHeight);
	textFont('Helvetica');
	rotButton = createButton('<span style="font-size:18px;line-height:0;vertical-align:-2px">↻</span>&nbsp; Rotate');
	rotButton.attribute('title', 'Rotate the board 90° clockwise');
	rotButton.position(M, M);
	rotButton.style('font', '14px Helvetica, Arial, sans-serif');
	rotButton.style('padding', '7px 12px');
	rotButton.style('color', '#1a1a1a');
	rotButton.style('background', '#f2f1ee');
	rotButton.style('border', '1px solid #1a1a1a');
	rotButton.style('border-radius', '0');
	rotButton.style('cursor', 'pointer');
	rotButton.mousePressed(() => {
		rot = (rot + 1) % 4;
		rotStart = millis();
		localStorage.setItem('tapRot', rot);
	});
}

// board mm -> board mm as drawn, after rot quarter turns clockwise about the centre
function turn(x, y) {
	for (let k = 0; k < rot; k++)
		[x, y] = [BOARD - y, x];
	return [x, y];
}

function windowResized() {
	resizeCanvas(windowWidth, windowHeight);
}

// Wide screens: the board uses the full height, centred, or moved right just enough to clear the readout
// bottom-left. If it can't clear it: the board under the Rotate button, with the readout under the board.
function layout() {
	const top = M + 48;	// below the Rotate button
	const wSide = height - 2 * M;
	const wOx = Math.max((width - wSide) / 2, M + READ_W);
	if (wOx + wSide <= width - M)
		return { s: wSide / BOARD, ox: wOx, oy: M, rx: M, ry: height - M };
	const side = Math.max(100, Math.min(width - 2 * M, height - top - READ_H - M));
	const ox = (width - side) / 2;
	return { s: side / BOARD, ox: ox, oy: top, rx: ox, ry: top + side + READ_H - 8 };
}

function drawBoard(g) {
	const P = (x, y) => { const [u, v] = turn(x, y); return [g.ox + u * g.s, g.oy + v * g.s]; };
	fill(255);
	stroke(...INK);
	strokeWeight(1);
	rect(g.ox, g.oy, BOARD * g.s, BOARD * g.s);

	// faint 50 mm grid
	stroke(...LINE);
	for (const v of GRID) {
		line(...P(v, 0), ...P(v, BOARD));
		line(...P(0, v), ...P(BOARD, v));
	}

	// discs, kept quiet
	textAlign(CENTER, CENTER);
	textSize(11);
	for (const [x, y, name, used] of DISCS) {
		const [px, py] = P(x, y);
		stroke(used ? 190 : 215);
		strokeWeight(1);
		fill(used ? 240 : 255);
		ellipse(px, py, 20 * g.s, 20 * g.s);
		noStroke();
		fill(used ? 140 : 200);
		text(name, px, py);
	}

	// taps: the latest one red; earlier ones grey, each a little fainter than the one after it,
	// and all fading out over 10 s
	noStroke();
	for (let i = 0; i < history.length; i++) {
		const h = history[i];
		const [px, py] = P(h.x, h.y);
		if (i === history.length - 1) {
			fill(...RED);
			ellipse(px, py, 12, 12);
		} else {
			const newer = history.length - 1 - i;	// taps since this one
			const t = 1 - (millis() - h.born) / FADE_MS;
			if (t <= 0) continue;
			fill(...INK, 140 * Math.pow(FADE, newer - 1) * t);
			ellipse(px, py, 6, 6);
		}
	}
}

// x and y in fixed-width slots, so nothing moves when a value changes from 2 to 3 digits
function drawReadout(g) {
	const h = history.length ? history[history.length - 1] : null;
	const unsure = lastUnsure && millis() - lastUnsure.born < 2000;
	const big = 30;
	let cx = g.rx;
	const base = g.ry - 26;
	noStroke();
	textAlign(LEFT, BASELINE);
	textSize(big);
	textStyle(NORMAL);
	const numW = textWidth('000');
	const slot = (label, value) => {
		fill(...MUTED);
		textStyle(NORMAL);
		text(label, cx, base);
		cx += textWidth(label + ' ');
		fill(...INK);
		textStyle(BOLD);
		textAlign(RIGHT, BASELINE);
		text(value, cx + numW, base);
		textAlign(LEFT, BASELINE);
		cx += numW + textWidth('  ');
	};
	const show = h && !unsure;
	slot('x', show ? h.x.toFixed(0) : '–');
	slot('y', show ? h.y.toFixed(0) : '–');
	fill(...MUTED);
	textStyle(NORMAL);
	text('mm', cx, base);

	textSize(14);
	fill(...(unsure ? RED : MUTED));
	const line2 = unsure ? 'not sure, tap again'
		: h ? `match ${h.score.toFixed(2)}` : 'tap the board';
	text(line2, g.rx, g.ry);
}

function draw() {
	background(242, 241, 238);
	const data = Bela.data.buffers[0];
	if (data && data.length >= 6 && data[3] !== lastTap) {
		lastTap = data[3];
		if (data[5] > 0.5) {
			history.push({ x: data[0], y: data[1], score: data[2], born: millis() });
			if (history.length > KEEP) history.shift();
			lastUnsure = null;
		} else {
			lastUnsure = { score: data[2], born: millis() };
		}
	}

	const g = layout();
	// The board is drawn in its new orientation, starting a quarter turn back and easing clockwise into place.
	const k = Math.min(1, (millis() - rotStart) / ROT_MS);
	const ease = 1 - Math.pow(1 - k, 3);
	push();
	if (k < 1) {
		const c = BOARD * g.s / 2;
		translate(g.ox + c, g.oy + c);
		rotate(-(1 - ease) * HALF_PI);
		translate(-(g.ox + c), -(g.oy + c));
	}
	drawBoard(g);
	pop();
	drawReadout(g);
}
