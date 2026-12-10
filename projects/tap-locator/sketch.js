// Tap locator display (p5.js, served by Bela at http://192.168.7.2/gui).
// Buffer 0 from render.cpp: [position in mm from disc 1, match score, tap number, tap time in s, sure (1/0),
// best-matching calibration mark in mm]

const BOARD_MM = 250;		// disc 1 at 0 mm, disc 2 at 250 mm
const MARK_STEP_MM = 25;
let lastTap = 0;
let history = [];		// recent located taps: {mm, score, born}
let lastUnsure = null;		// latest tap that didn't match any position well enough

function setup() {
	createCanvas(windowWidth, windowHeight);
	textFont('Helvetica');
}

function windowResized() {
	resizeCanvas(windowWidth, windowHeight);
}

function mmToX(mm) {
	const margin = width * 0.1;
	return margin + (mm / BOARD_MM) * (width - 2 * margin);
}

function scoreColour(score) {
	if (score >= 0.9) return color(60, 190, 110);
	if (score >= 0.8) return color(240, 170, 40);
	return color(220, 70, 60);
}

function draw() {
	background(24);
	const y = height * 0.5;
	const data = Bela.data.buffers[0];
	if (data && data.length >= 6 && data[2] !== lastTap) {
		lastTap = data[2];
		if (data[4] > 0.5) {
			history.push({ mm: data[0], score: data[1], mark: data[5], born: millis() });
			if (history.length > 8) history.shift();
			lastUnsure = null;
		} else {
			lastUnsure = { score: data[1], born: millis() };
		}
	}

	// board and marks
	stroke(120);
	strokeWeight(4);
	line(mmToX(0), y, mmToX(BOARD_MM), y);
	noStroke();
	fill(150);
	textAlign(CENTER, TOP);
	textSize(14);
	for (let mm = MARK_STEP_MM; mm < BOARD_MM; mm += MARK_STEP_MM) {
		rect(mmToX(mm) - 1, y - 10, 2, 20);
		text(mm, mmToX(mm), y + 18);
	}
	// discs
	for (const [mm, name] of [[0, 'disc 1'], [BOARD_MM, 'disc 2']]) {
		fill(200, 160, 60);
		ellipse(mmToX(mm), y, 34, 34);
		fill(220);
		text(name, mmToX(mm), y + 26);
	}

	// past taps fade out, latest is large and pulses briefly
	for (let i = 0; i < history.length; i++) {
		const h = history[i];
		const latest = i === history.length - 1;
		const c = scoreColour(h.score);
		if (latest) {
			const age = (millis() - h.born) / 1000;
			const r = 40 + 30 * Math.max(0, 1 - age * 3);
			fill(red(c), green(c), blue(c), 230);
			ellipse(mmToX(h.mm), y, r, r);
		} else {
			fill(red(c), green(c), blue(c), 60 + 20 * i);
			ellipse(mmToX(h.mm), y, 16, 16);
		}
	}

	// readout
	fill(235);
	textAlign(CENTER, BOTTOM);
	textSize(Math.min(48, width / 18));
	if (lastUnsure && millis() - lastUnsure.born < 2000) {
		fill(200);
		text(`Tap ${lastTap}: not sure`, width / 2, y - 70);
		textSize(18);
		fill(scoreColour(lastUnsure.score));
		text(`best match only ${lastUnsure.score.toFixed(2)}`, width / 2, y - 40);
	} else if (history.length) {
		const h = history[history.length - 1];
		text(`Tap ${lastTap}: ${h.mm.toFixed(0)} mm from disc 1`, width / 2, y - 70);
		textSize(18);
		fill(scoreColour(h.score));
		text(`match ${h.score.toFixed(2)} · nearest calibration mark ${h.mark.toFixed(0)} mm`, width / 2, y - 40);
	} else {
		text('Tap the board', width / 2, y - 70);
	}
}
