// Demo modes for the remote board page (index.html loads this file and adds these after Locator).
// Each mode: { id, name, enter(api)?, tap(x, y, api), draw(ctx, api), panel(el, api) }.
// x, y are in view mm (rotation already applied), inside the 250 mm active square (35–285 on each axis):
// index.html drops "not sure" taps and taps outside it, and draws the raw-tap dot. The design leans on the
// locator's accuracy (13.5 mm RMS, 96 % within 20 mm, T45), so the smallest target is 62.5 mm (a 4 × 4 cell).
(function () {
	const A = 35, S = 250, C = 160, CELL = 62.5, R = 125;
	const INK = "#1a1a1a", TILE = "#e9e7e2", MUTED = "#78766f", RED = "#d9381e", WHITE = "#ffffff";
	const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

	// mix two #rrggbb colours, p = 0..1
	function mix(a, b, p) {
		const pa = [1, 3, 5].map((i) => parseInt(a.substr(i, 2), 16)), pb = [1, 3, 5].map((i) => parseInt(b.substr(i, 2), 16));
		return "rgb(" + pa.map((v, i) => Math.round(v + (pb[i] - v) * p)).join(",") + ")";
	}
	const ease = (t) => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
	function cellOf(x, y, n) {		// n × n grid over the active square -> [col, row]
		const s = S / n;
		return [Math.min(n - 1, Math.floor((x - A) / s)), Math.min(n - 1, Math.floor((y - A) / s))];
	}
	function text(ctx, api, str, x, y, size, color, align = "center", weight = 400) {
		ctx.font = api.font(size, weight); ctx.fillStyle = color; ctx.textAlign = align; ctx.textBaseline = "middle";
		ctx.fillText(str, x, y);
	}

	// ================================================================== 1. Colour wheel
	function hsv(h, s, v) {
		const f = (n) => { const k = (n + h / 60) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); };
		return [f(5), f(3), f(1)].map((c) => Math.round(c * 255));
	}
	const hex = (rgb) => "#" + rgb.map((c) => c.toString(16).padStart(2, "0")).join("");
	const colour = {
		id: "colour", name: "Colour",
		h: 0, s: 0, v: 1, picked: false, undo: [], saved: [], img: null, imgV: -1, flash: { key: null, t: 0 },
		enter() {
			try { this.saved = JSON.parse(localStorage.getItem("tapColours") || "[]").slice(0, 5); } catch (e) { this.saved = []; }
		},
		wheel() {				// wheel image for the current brightness, 1 px per mm × 2
			if (this.imgV === this.v) return this.img;
			const n = 500, c = document.createElement("canvas"); c.width = c.height = n;
			const g = c.getContext("2d"), im = g.createImageData(n, n);
			for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
				const dx = (i + 0.5) / n * 2 - 1, dy = (j + 0.5) / n * 2 - 1, d = Math.hypot(dx, dy), o = 4 * (j * n + i);
				if (d > 1) { im.data[o + 3] = 0; continue; }
				const h = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360, rgb = hsv(h, d, this.v);
				im.data[o] = rgb[0]; im.data[o + 1] = rgb[1]; im.data[o + 2] = rgb[2];
				im.data[o + 3] = d > 0.995 ? Math.round(255 * (1 - d) / 0.005) : 255;
			}
			g.putImageData(im, 0, 0);
			this.img = c; this.imgV = this.v;
			return c;
		},
		current() { return hex(hsv(this.h, this.s, this.v)); },
		push() { this.undo.push([this.h, this.s, this.v, this.picked]); if (this.undo.length > 50) this.undo.shift(); },
		tap(x, y, api) {
			const dx = x - C, dy = y - C, d = Math.hypot(dx, dy);
			if (d <= R) {
				if (!api.debounce("wheel")) return;
				this.push();
				this.h = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360; this.s = Math.min(1, d / R); this.picked = true;
			} else {
				const key = (y < C ? "t" : "b") + (x < C ? "l" : "r");
				if (!api.debounce(key)) return;
				if (key === "tl") { this.push(); this.v = Math.max(0.1, +(this.v - 0.15).toFixed(2)); }
				else if (key === "tr") { this.push(); this.v = Math.min(1, +(this.v + 0.15).toFixed(2)); }
				else if (key === "bl") { const u = this.undo.pop(); if (u) [this.h, this.s, this.v, this.picked] = u; }
				else {
					const c = this.current();
					this.saved = [c].concat(this.saved.filter((s) => s !== c)).slice(0, 5);
					try { localStorage.setItem("tapColours", JSON.stringify(this.saved)); } catch (e) {}
				}
				this.flash = { key: key, t: api.now() };
			}
			api.refresh();
		},
		draw(ctx, api) {
			ctx.drawImage(this.wheel(), C - R, C - R, 2 * R, 2 * R);
			ctx.strokeStyle = "rgba(0,0,0,0.15)"; ctx.lineWidth = api.px(1);
			ctx.beginPath(); ctx.arc(C, C, R, 0, 2 * Math.PI); ctx.stroke();
			if (this.picked) {
				const a = this.h * Math.PI / 180, px = C + this.s * R * Math.cos(a), py = C + this.s * R * Math.sin(a);
				ctx.lineWidth = api.px(2.5); ctx.strokeStyle = WHITE;
				ctx.beginPath(); ctx.arc(px, py, 7, 0, 2 * Math.PI); ctx.stroke();
				ctx.lineWidth = api.px(1); ctx.strokeStyle = INK;
				ctx.beginPath(); ctx.arc(px, py, 8.5, 0, 2 * Math.PI); ctx.stroke();
			}
			// corners outside the wheel
			const lab = { tl: ["Darker", A + 14, A + 12], tr: ["Lighter", A + S - 14, A + 12], bl: ["Undo", A + 14, A + S - 12], br: ["Save", A + S - 14, A + S - 12] };
			for (const key in lab) {
				const [name, x, y] = lab[key];
				const f = this.flash.key === key ? 1 - (api.now() - this.flash.t) / 400 : 0;
				text(ctx, api, name, x, y, 9, f > 0 ? mix("#78766f", "#1a1a1a", f) : MUTED, key[1] === "l" ? "left" : "right", f > 0 ? 700 : 400);
				ctx.textAlign = "center";
			}
		},
		panel(el) {
			const c = this.current();
			el.innerHTML = `<div class="swatch" style="background:${c}"></div>` +
				`<div class="big" style="margin-top:10px;font-variant-numeric:tabular-nums">${c.toUpperCase()}</div>` +
				`<div class="sub">brightness ${Math.round(this.v * 100)} %</div>` +
				(this.saved.length ? `<div class="row" style="margin-top:14px">${this.saved.map((s) => `<div class="mini" title="${s}" style="background:${s}"></div>`).join("")}</div>` +
					`<div class="sub">saved</div>` : `<div class="sub" style="margin-top:14px">tap Save (bottom right) to keep a colour</div>`);
		}
	};

	// ================================================================== 2. Smart home
	// 4 × 4 cells of 62.5 mm: [id, name, col, row, cols, rows]
	const TILES = [
		["living", "Living room", 0, 0, 2, 1], ["kitchen", "Kitchen", 2, 0, 2, 1],
		["bedroom", "Bedroom", 0, 1, 1, 1], ["lamp", "Lamp", 1, 1, 1, 1], ["heating", "Heating", 2, 1, 2, 1],
		["music", "Music", 0, 2, 2, 2], ["fan", "Fan", 2, 2, 1, 1], ["blinds", "Blinds", 3, 2, 1, 1],
		["movie", "Movie", 2, 3, 1, 1], ["alloff", "All off", 3, 3, 1, 1],
	];
	const HEAT = ["Off", "18°", "20°", "22°"];
	const TRACKS = ["Morning", "Drift", "Low light", "Northbound", "Static"];
	const icons = {
		bulb(c, x, y, s) { c.beginPath(); c.arc(x, y - s * 0.15, s * 0.32, Math.PI * 0.8, Math.PI * 2.2); c.lineTo(x + s * 0.14, y + s * 0.3); c.lineTo(x - s * 0.14, y + s * 0.3); c.closePath(); c.stroke(); c.beginPath(); c.moveTo(x - s * 0.12, y + s * 0.44); c.lineTo(x + s * 0.12, y + s * 0.44); c.stroke(); },
		heat(c, x, y, s) { for (const dx of [-0.25, 0, 0.25]) { c.beginPath(); c.moveTo(x + dx * s, y + s * 0.4); c.bezierCurveTo(x + dx * s - s * 0.15, y + s * 0.15, x + dx * s + s * 0.15, y - s * 0.1, x + dx * s, y - s * 0.4); c.stroke(); } },
		music(c, x, y, s) { c.beginPath(); c.moveTo(x - s * 0.1, y + s * 0.3); c.lineTo(x - s * 0.1, y - s * 0.4); c.lineTo(x + s * 0.3, y - s * 0.5); c.lineTo(x + s * 0.3, y + s * 0.2); c.stroke(); c.beginPath(); c.arc(x - s * 0.22, y + s * 0.3, s * 0.12, 0, 7); c.fill(); c.beginPath(); c.arc(x + s * 0.18, y + s * 0.2, s * 0.12, 0, 7); c.fill(); },
		fan(c, x, y, s) { for (let i = 0; i < 3; i++) { const a = i * 2.094; c.beginPath(); c.ellipse(x + Math.cos(a) * s * 0.22, y + Math.sin(a) * s * 0.22, s * 0.24, s * 0.1, a, 0, 7); c.stroke(); } },
		blinds(c, x, y, s) { c.strokeRect(x - s * 0.4, y - s * 0.4, s * 0.8, s * 0.8); for (const dy of [-0.2, 0, 0.2]) { c.beginPath(); c.moveTo(x - s * 0.4, y + dy * s); c.lineTo(x + s * 0.4, y + dy * s); c.stroke(); } },
		movie(c, x, y, s) { c.strokeRect(x - s * 0.42, y - s * 0.3, s * 0.84, s * 0.6); c.beginPath(); c.moveTo(x - s * 0.1, y - s * 0.14); c.lineTo(x + s * 0.16, y); c.lineTo(x - s * 0.1, y + s * 0.14); c.closePath(); c.fill(); },
		power(c, x, y, s) { c.beginPath(); c.arc(x, y + s * 0.05, s * 0.36, -Math.PI * 0.3, Math.PI * 1.3); c.stroke(); c.beginPath(); c.moveTo(x, y - s * 0.45); c.lineTo(x, y); c.stroke(); },
	};
	const ICON = { living: "bulb", kitchen: "bulb", bedroom: "bulb", lamp: "bulb", heating: "heat", music: "music", fan: "fan", blinds: "blinds", movie: "movie", alloff: "power" };
	const home = {
		id: "home", name: "Home",
		on: {}, heat: 0, playing: false, track: 0, changed: {}, flashes: {}, last: "",
		isOn(id) { return id === "heating" ? this.heat > 0 : id === "music" ? this.playing : !!this.on[id]; },
		set(id, v) { if (this.isOn(id) !== v) this.changed[id] = performance.now(); this.on[id] = v; },
		state(id) {
			if (id === "heating") return HEAT[this.heat];
			if (id === "blinds") return this.on.blinds ? "Open" : "Closed";
			if (id === "music") return this.playing ? "Playing" : "Paused";
			if (id === "movie" || id === "alloff") return "Scene";
			return this.isOn(id) ? "On" : "Off";
		},
		everythingOff(except) {
			for (const id of ["living", "kitchen", "bedroom", "lamp", "fan", "blinds"]) if (!except || !except.includes(id)) this.set(id, false);
			if (this.heat) { this.changed.heating = performance.now(); this.heat = 0; }
			if (this.playing) { this.changed.music = performance.now(); this.playing = false; }
		},
		tap(x, y, api) {
			const [c, r] = cellOf(x, y, 4);
			const t = TILES.find((t) => c >= t[2] && c < t[2] + t[4] && r >= t[3] && r < t[3] + t[5]);
			if (!t) return;
			const id = t[0];
			let key = id;
			if (id === "music") key = r === 2 ? "music-play" : c === 0 ? "music-prev" : "music-next";
			if (!api.debounce(key)) return;
			const now = api.now();
			if (id === "heating") { this.heat = (this.heat + 1) % 4; this.changed.heating = now; this.last = "Heating " + HEAT[this.heat].toLowerCase(); }
			else if (key === "music-play") { this.playing = !this.playing; this.changed.music = now; this.last = (this.playing ? "Playing " : "Paused ") + TRACKS[this.track]; }
			else if (key === "music-prev" || key === "music-next") {
				this.track = (this.track + (key === "music-next" ? 1 : TRACKS.length - 1)) % TRACKS.length;
				this.flashes[key] = now; this.last = "Track: " + TRACKS[this.track];
			}
			else if (id === "movie") { this.everythingOff(["lamp", "blinds"]); this.set("lamp", true); this.set("blinds", true); this.flashes.movie = now; this.last = "Movie scene"; }
			else if (id === "alloff") { this.everythingOff(); this.flashes.alloff = now; this.last = "Everything off"; }
			else { this.set(id, !this.on[id]); this.last = t[1] + " " + this.state(id).toLowerCase(); }
			api.refresh();
		},
		draw(ctx, api) {
			const g = 2.5, now = api.now();
			for (const [id, name, c, r, w, h] of TILES) {
				const x = A + c * CELL + g, y = A + r * CELL + g, tw = w * CELL - 2 * g, th = h * CELL - 2 * g;
				const on = this.isOn(id);
				const k = ease((now - (this.changed[id] || -1e9)) / 220);
				let p = on ? k : 1 - k;					// 1 = on (ink fill)
				if (this.flashes[id]) p = Math.max(p, 1 - (now - this.flashes[id]) / 600);
				const fill = mix(TILE, INK, p), fg = p > 0.5 ? WHITE : INK, sub = p > 0.5 ? "#c9c7c1" : MUTED;
				api.rrect(ctx, x, y, tw, th, 6); ctx.fillStyle = fill; ctx.fill();
				ctx.strokeStyle = fg; ctx.fillStyle = fg; ctx.lineWidth = Math.max(api.px(1.5), 1.1);
				if (id === "music") {
					icons.music(ctx, x + 14, y + 14, 14);
					text(ctx, api, "Music", x + 28, y + 12, 9, fg, "left", 600);
					text(ctx, api, TRACKS[this.track], x + 28, y + 24, 8, sub, "left");
					// top half: play / pause
					const cx = x + tw / 2, cy = y + th * 0.3 + 4;
					ctx.fillStyle = fg;
					if (this.playing) { ctx.fillRect(cx - 7, cy - 9, 5, 18); ctx.fillRect(cx + 2, cy - 9, 5, 18); }
					else { ctx.beginPath(); ctx.moveTo(cx - 6, cy - 10); ctx.lineTo(cx + 9, cy); ctx.lineTo(cx - 6, cy + 10); ctx.closePath(); ctx.fill(); }
					// bottom quarters: previous / next
					ctx.strokeStyle = p > 0.5 ? "rgba(255,255,255,0.18)" : "rgba(0,0,0,0.08)"; ctx.lineWidth = api.px(1);
					api.line(ctx, x + 8, y + th / 2 + g, x + tw - 8, y + th / 2 + g);
					api.line(ctx, x + tw / 2, y + th / 2 + g + 8, x + tw / 2, y + th - 8);
					for (const [key, qx, dir] of [["music-prev", x + tw / 4, -1], ["music-next", x + tw * 3 / 4, 1]]) {
						const qy = y + th * 0.75, f = this.flashes[key] ? 1 - (now - this.flashes[key]) / 300 : 0;
						const s = 1 + 0.25 * Math.max(0, f);
						ctx.fillStyle = fg;
						ctx.beginPath(); ctx.moveTo(qx - dir * 6 * s, qy - 7 * s); ctx.lineTo(qx + dir * 5 * s, qy); ctx.lineTo(qx - dir * 6 * s, qy + 7 * s); ctx.closePath(); ctx.fill();
						ctx.fillRect(qx + dir * 5 * s - (dir > 0 ? 0 : 2.5 * s), qy - 7 * s, 2.5 * s, 14 * s);
					}
				} else if (w === 2) {				// wide: icon, name, state
					icons[ICON[id]](ctx, x + 18, y + th / 2, 18);
					text(ctx, api, name, x + 36, y + th / 2 - 6, 9, fg, "left", 600);
					text(ctx, api, this.state(id), x + 36, y + th / 2 + 7, 8, sub, "left");
				} else {							// small: icon, name
					icons[ICON[id]](ctx, x + tw / 2, y + th / 2 - 7, 18);
					text(ctx, api, name, x + tw / 2, y + th - 11, 8, fg, "center", 600);
				}
			}
		},
		panel(el) {
			const n = ["living", "kitchen", "bedroom", "lamp", "fan", "blinds", "heating", "music"].filter((id) => this.isOn(id)).length;
			el.innerHTML = `<div class="big">${n ? n + " on" : "All off"}</div><div class="sub">${esc(this.last || "tap a tile")}</div>`;
		}
	};

	// ================================================================== 3. Noughts and crosses
	const LINES = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 3, 6], [1, 4, 7], [2, 5, 8], [0, 4, 8], [2, 4, 6]];
	function winner(b) {
		for (const l of LINES) if (b[l[0]] && b[l[0]] === b[l[1]] && b[l[0]] === b[l[2]]) return { who: b[l[0]], line: l };
		return b.every((v) => v) ? { who: null, line: null } : null;
	}
	const game = {
		id: "game", name: "Noughts and crosses",
		b: Array(9).fill(""), turn: "X", vsCpu: true, over: null, shake: { i: -1, t: 0 }, placed: {}, timer: null,
		enter() { try { this.vsCpu = localStorage.getItem("tapGameCpu") !== "0"; } catch (e) {} },
		reset() { this.b = Array(9).fill(""); this.turn = "X"; this.over = null; this.placed = {}; clearTimeout(this.timer); this.timer = null; },
		place(i, api) {
			this.b[i] = this.turn; this.placed[i] = api.now();
			this.over = winner(this.b);
			if (!this.over) this.turn = this.turn === "X" ? "O" : "X";
			api.refresh();
			if (!this.over && this.vsCpu && this.turn === "O") this.timer = setTimeout(() => { this.timer = null; this.place(this.cpu(), api); }, 450);
		},
		cpu() {			// win, else block, else the centre, else any free cell: blocks the obvious, still beatable (no fork play)
			const free = this.b.map((v, i) => v ? -1 : i).filter((i) => i >= 0);
			for (const who of ["O", "X"]) for (const i of free) {
				const t = this.b.slice(); t[i] = who;
				if (winner(t) && winner(t).who === who) return i;
			}
			if (!this.b[4]) return 4;
			return free[Math.floor(Math.random() * free.length)];
		},
		tap(x, y, api) {
			const [c, r] = cellOf(x, y, 3), i = r * 3 + c;
			if (this.over) { if (api.debounce("new")) { this.reset(); api.refresh(); } return; }
			if (!api.debounce("cell" + i)) return;
			if (this.timer) return;							// the computer is thinking
			if (this.b[i]) { this.shake = { i: i, t: api.now() }; return; }
			this.place(i, api);
		},
		draw(ctx, api) {
			const s = S / 3, now = api.now();
			ctx.strokeStyle = INK; ctx.lineWidth = Math.max(api.px(1.5), 1);
			for (const k of [1, 2]) { api.line(ctx, A + k * s, A + 8, A + k * s, A + S - 8); api.line(ctx, A + 8, A + k * s, A + S - 8, A + k * s); }
			for (let i = 0; i < 9; i++) {
				if (!this.b[i]) continue;
				let cx = A + (i % 3 + 0.5) * s, cy = A + (Math.floor(i / 3) + 0.5) * s;
				if (this.shake.i === i) { const t = (now - this.shake.t) / 300; if (t < 1) cx += Math.sin(t * 30) * 4 * (1 - t); }
				const grow = ease((now - (this.placed[i] || 0)) / 180), m = s * 0.26 * grow;
				const dim = this.over && this.over.line && !this.over.line.includes(i);
				ctx.globalAlpha = dim ? 0.25 : 1;
				ctx.lineWidth = 5; ctx.lineCap = "round";
				if (this.b[i] === "X") { ctx.strokeStyle = INK; api.line(ctx, cx - m, cy - m, cx + m, cy + m); api.line(ctx, cx + m, cy - m, cx - m, cy + m); }
				else { ctx.strokeStyle = RED; ctx.beginPath(); ctx.arc(cx, cy, m * 1.1, 0, 2 * Math.PI); ctx.stroke(); }
				ctx.globalAlpha = 1; ctx.lineCap = "butt";
			}
			if (this.over && this.over.line) {
				const [a, , c] = this.over.line, p = (i) => [A + (i % 3 + 0.5) * s, A + (Math.floor(i / 3) + 0.5) * s];
				const [x1, y1] = p(a), [x2, y2] = p(c), dx = (x2 - x1) * 0.18, dy = (y2 - y1) * 0.18;
				ctx.strokeStyle = this.over.who === "X" ? INK : RED; ctx.lineWidth = 3; ctx.lineCap = "round";
				api.line(ctx, x1 - dx, y1 - dy, x2 + dx, y2 + dy); ctx.lineCap = "butt";
			}
		},
		panel(el, api) {
			let msg, sub;
			if (this.over) {
				msg = !this.over.who ? "Draw" : this.vsCpu ? (this.over.who === "X" ? "You win" : "Computer wins") : this.over.who + " wins";
				sub = "tap anywhere to play again";
			} else if (this.vsCpu) { msg = this.turn === "X" ? "Your turn" : "Computer…"; sub = "you are X"; }
			else { msg = this.turn + " to play"; sub = "two players"; }
			el.innerHTML = `<div class="big">${msg}</div><div class="sub">${sub}</div>` +
				`<div class="seg" style="margin-top:14px"><button class="btn${this.vsCpu ? " on" : ""}" data-v="1">vs computer</button>` +
				`<button class="btn${this.vsCpu ? "" : " on"}" data-v="0">two players</button></div>`;
			el.querySelectorAll("button").forEach((b) => b.onclick = () => {
				this.vsCpu = b.dataset.v === "1";
				try { localStorage.setItem("tapGameCpu", this.vsCpu ? "1" : "0"); } catch (e) {}
				this.reset(); api.refresh();
			});
		}
	};

	// ================================================================== 4. Drum pad (synthesised, no sample files)
	let ac = null, master = null, noiseBuf = null;
	function audio() {
		if (!ac) {
			const AC = window.AudioContext || window.webkitAudioContext;
			if (!AC) return null;
			ac = new AC(); master = ac.createGain(); master.gain.value = 0.8; master.connect(ac.destination);
			noiseBuf = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
			const d = noiseBuf.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
		}
		return ac;
	}
	window.TapAudio = { resume() { const a = audio(); if (a && a.state !== "running") a.resume().then(() => drums.refreshSoon && drums.refreshSoon()); } };
	function env(g, t, peak, attack, decay) {
		g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + attack); g.gain.exponentialRampToValueAtTime(0.0001, t + attack + decay);
	}
	function tone(type, f0, f1, sweep, peak, decay, dest) {
		const t = ac.currentTime, o = ac.createOscillator(), g = ac.createGain();
		o.type = type; o.frequency.setValueAtTime(f0, t); if (f1) o.frequency.exponentialRampToValueAtTime(f1, t + sweep);
		env(g, t, peak, 0.002, decay); o.connect(g).connect(dest || master); o.start(t); o.stop(t + decay + 0.05);
	}
	function noise(filter, freq, q, peak, attack, decay, at = 0) {
		const t = ac.currentTime + at, n = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain();
		n.buffer = noiseBuf; f.type = filter; f.frequency.value = freq; f.Q.value = q;
		env(g, t, peak, attack, decay); n.connect(f).connect(g).connect(master); n.start(t); n.stop(t + attack + decay + 0.05);
	}
	function metal(freqs, peak, decay) {		// a few square waves through a band-pass (808-style hats, ride, cowbell)
		const t = ac.currentTime, f = ac.createBiquadFilter(), g = ac.createGain();
		f.type = "bandpass"; f.frequency.value = freqs.length > 2 ? 9000 : 800; f.Q.value = freqs.length > 2 ? 0.8 : 3;
		env(g, t, peak, 0.002, decay); f.connect(g).connect(master);
		for (const fr of freqs) { const o = ac.createOscillator(); o.type = "square"; o.frequency.value = fr; o.connect(f); o.start(t); o.stop(t + decay + 0.05); }
	}
	const HAT = [205, 304, 369, 523, 540, 800].map((v) => v * 1.7);
	const PADS = [
		["Kick", () => tone("sine", 150, 45, 0.12, 1, 0.45)],
		["Deep kick", () => tone("sine", 110, 35, 0.2, 1, 0.7)],
		["Tight kick", () => { tone("sine", 190, 55, 0.06, 1, 0.22); noise("highpass", 3000, 0.7, 0.15, 0.001, 0.01); }],
		["808", () => tone("sine", 70, 48, 0.4, 0.9, 1.2)],
		["Snare", () => { tone("triangle", 200, 160, 0.05, 0.5, 0.1); noise("highpass", 1200, 0.7, 0.6, 0.001, 0.18); }],
		["Rim", () => { tone("square", 1700, 0, 0, 0.25, 0.03); noise("bandpass", 2500, 4, 0.3, 0.001, 0.03); }],
		["Clap", () => { for (const at of [0, 0.011, 0.022]) noise("bandpass", 1400, 1.5, 0.6, 0.001, 0.012, at); noise("bandpass", 1400, 1.5, 0.5, 0.001, 0.16, 0.03); }],
		["Brush", () => noise("bandpass", 3500, 0.8, 0.35, 0.03, 0.25)],
		["Closed hat", () => metal(HAT, 0.25, 0.05)],
		["Open hat", () => metal(HAT, 0.22, 0.4)],
		["Pedal hat", () => { metal(HAT, 0.15, 0.08); noise("bandpass", 6000, 1, 0.1, 0.001, 0.05); }],
		["Ride", () => { metal(HAT.map((v) => v * 0.8), 0.14, 0.9); tone("sine", 3200, 0, 0, 0.05, 0.6); }],
		["High tom", () => tone("sine", 260, 170, 0.25, 0.8, 0.35)],
		["Low tom", () => tone("sine", 160, 95, 0.3, 0.9, 0.45)],
		["Cowbell", () => metal([540, 800], 0.35, 0.3)],
		["Shaker", () => noise("bandpass", 6000, 1.2, 0.35, 0.015, 0.07)],
	];
	const ROWS = ["kicks", "snares", "hats", "percussion"];
	const drums = {
		id: "drums", name: "Drum pad",
		hits: {}, last: "",
		tap(x, y, api) {
			const [c, r] = cellOf(x, y, 4), i = r * 4 + c;
			if (!api.debounce("pad" + i)) return;
			this.hits[i] = api.now(); this.last = PADS[i][0];
			const a = audio();
			if (a && a.state === "running") PADS[i][1]();
			api.refresh();
		},
		draw(ctx, api) {
			const g = 2.5, now = api.now();
			for (let i = 0; i < 16; i++) {
				const c = i % 4, r = Math.floor(i / 4), x = A + c * CELL + g, y = A + r * CELL + g, w = CELL - 2 * g;
				const p = this.hits[i] ? Math.max(0, 1 - (now - this.hits[i]) / 250) : 0;
				api.rrect(ctx, x, y, w, w, 6); ctx.fillStyle = mix(TILE, INK, p); ctx.fill();
				text(ctx, api, PADS[i][0], x + w / 2, y + w / 2, 8, p > 0.5 ? WHITE : INK, "center", 600);
				if (c === 0) text(ctx, api, ROWS[r], x + 5, y + 8, 6.5, p > 0.5 ? "#c9c7c1" : MUTED, "left");
			}
		},
		panel(el, api) {
			this.refreshSoon = () => api.refresh();
			const a = ac, off = !a || a.state !== "running";
			el.innerHTML = `<div class="big">${esc(this.last || "Tap a pad")}</div>` +
				(off ? `<div class="sub warn">click anywhere on this page once to turn sound on</div>` : `<div class="sub">rows: kicks, snares, hats, percussion</div>`);
		}
	};

	window.TapDemos = [colour, home, game, drums];
})();
