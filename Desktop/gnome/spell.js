import Cairo from 'cairo';

// 在未裁切的原图坐标里绘制。只采样当前事件，不累积粒子，也不重放错过的触发。
const TAU = 2 * Math.PI;
const WINE = [.56, .055, .19];
const ROSE = [1, .32, .42];
const SILVER = [1, .97, 1];
const GOLD = [1, .83, .55];
const mix = (a, b, t) => a + (b - a) * t;
const clamp = t => Math.max(0, Math.min(1, t));

// 织桌接着用同一枚 Token、丝线和余光。
export {token, thread, spark, light, mix, reveal, GOLD, SILVER};

function spark(cr, x, y, r, color, alpha = 1) {
    cr.moveTo(x, y - r);
    cr.lineTo(x + r * .23, y - r * .22);
    cr.lineTo(x + r * .8, y);
    cr.lineTo(x + r * .23, y + r * .22);
    cr.lineTo(x, y + r);
    cr.lineTo(x - r * .23, y + r * .22);
    cr.lineTo(x - r * .8, y);
    cr.lineTo(x - r * .23, y - r * .22);
    cr.closePath();
    cr.setSourceRGBA(...WINE, .75 * alpha);
    cr.setLineWidth(2);
    cr.strokePreserve();
    cr.setSourceRGBA(...color, alpha);
    cr.fill();
}

function light(cr, x, y, radius, alpha) {
    const glow = new Cairo.RadialGradient(x, y, 0, x, y, radius);
    glow.addColorStopRGBA(0, ...GOLD, alpha);
    glow.addColorStopRGBA(.38, ...ROSE, .7 * alpha);
    glow.addColorStopRGBA(1, ...WINE, 0);
    cr.setSource(glow);
    cr.arc(x, y, radius, 0, TAU);
    cr.fill();
}

// 银丝、暗红包边和外侧的薄晕用同一条路径，亮暗桌面都看得见。
function thread(cr, alpha, fade) {
    for (const [color, width, strength] of [[ROSE, 11, .22], [WINE, 4.6, .92], [SILVER, 2, 1]]) {
        if (fade) {
            const trail = new Cairo.LinearGradient(...fade);
            trail.addColorStopRGBA(0, ...color, 0);
            trail.addColorStopRGBA(1, ...color, strength * alpha);
            cr.setSource(trail);
        } else {
            cr.setSourceRGBA(...color, strength * alpha);
        }
        cr.setLineWidth(width);
        cr.strokePreserve();
    }
    cr.newPath();
}

function token(cr, [x, y], size, turn) {
    if (size <= 0)
        return;
    cr.save();
    cr.translate(x, y);
    cr.scale(size, size);
    cr.rotate(turn);
    light(cr, 0, 0, 40, .86);
    // 一圈银切边、深红珐琅和中心的四芒星。外沿正好接住伸直的指腹。
    for (let i = 0; i < 8; i++)
        cr.lineTo(16.6 * Math.cos(i * TAU / 8), 16.6 * Math.sin(i * TAU / 8));
    cr.closePath();
    cr.setLineWidth(5);
    cr.setSourceRGB(.29, .025, .09);
    cr.strokePreserve();
    cr.setLineWidth(2.5);
    cr.setSourceRGB(...SILVER);
    cr.strokePreserve();
    const enamel = new Cairo.LinearGradient(-5, -15, 5, 15);
    enamel.addColorStopRGB(0, ...ROSE);
    enamel.addColorStopRGB(.45, ...WINE);
    enamel.addColorStopRGB(1, .24, .015, .09);
    cr.setSource(enamel);
    cr.fill();
    spark(cr, 0, 0, 13, SILVER);
    spark(cr, 10, -12, 6, GOLD);
    cr.restore();
}

function charge(cr, {cue, amount: t, tip, contact}) {
    const [x, y] = contact;
    const center = [x + 13, y - 10];
    if (cue === 'Gather') {
        const u = 1 - (1 - t) ** 2;
        const a = mix(tip[0] + 11, center[0], u);
        const b = mix(tip[1] - 13, center[1], u);
        light(cr, a, b, 31, u);
        for (let i = 0; i < 7; i++) {
            const angle = TAU * i / 7 + 2.4 * t;
            const r = (35 + 8 * (i % 3)) * (1 - t) + 6;
            spark(cr, a + r * Math.cos(angle), b + r * Math.sin(angle),
                4 + i % 3, i % 3 ? SILVER : GOLD, Math.sin(Math.PI * t));
        }
        token(cr, [a, b], clamp((t - .34) / .66), -.7 * (1 - t));
    } else if (cue === 'Hover') {
        const bob = Math.sin(t * Math.PI);
        token(cr, [center[0], center[1] - 4 * bob], 1, .15 * bob);
    } else {
        token(cr, center, 1 + .13 * Math.sin(Math.PI * t), .3 * t);
        light(cr, x, y, 41, 1 - t);
        cr.arc(x, y, 10 + 36 * t, 0, TAU);
        thread(cr, 1 - t);
        spark(cr, x, y, 19 * (1 - t), SILVER);
        for (let i = 0; i < 5; i++) {
            const a = TAU * i / 5 - .3;
            const r = 18 + 37 * t;
            spark(cr, x + r * Math.cos(a), y + r * Math.sin(a), 6, GOLD, 1 - t);
        }
    }
}

function fly(cr, {contact: [x, y], chair: {legs}, amount: t}) {
    // 从抬起的手向外绕开衣袖，掠过裙摆背面，落在远处可见的后脚。
    const [a, b] = legs[2];
    function at(u) {
        const v = 1 - u;
        return [v ** 3 * (x + 13) + 3 * v * u * (v * (x + 43) + u * (a + 200)) + u ** 3 * a,
            v ** 3 * (y - 10) + 3 * v * u * (v * (b - 85) + u * (b - 25)) + u ** 3 * b];
    }
    if (t > 0) {
        cr.moveTo(...at(Math.max(0, t - .32)));
        for (let i = 15; i >= 0; i--)
            cr.lineTo(...at(Math.max(0, t - i * .02)));
        thread(cr, 1, [...at(t - .32), ...at(t)]);
    }
    for (let i = .07; i < Math.min(t, .32); i += .105) {
        const [sx, sy] = at(t - i);
        spark(cr, sx - 8, sy + 7, 5, GOLD, 1 - i / .32);
    }
    token(cr, at(t), 1 - .5 * t, .3 + t * TAU);
}

// 足、下横档、软垫顶面、尖饰；纹理前沿和发光的引线共用这一高度。
function front(chair, cue, t) {
    const bottom = Math.max(...chair.legs.map(p => p[1])) + 9;
    const rail = Math.max(...chair.seat.map(p => p[1])) + 26;
    const pad = Math.min(...chair.seat.map(p => p[1])) - 29;
    return cue === 'Legs' ? mix(bottom, rail, t)
        : cue === 'Seat' ? mix(rail, pad, t) : mix(pad, chair.crown[1] - 25, t);
}

// 仅在编织时复制一次裁幅，前沿处的银红细丝沿木雕原有的透明轮廓爬升。
function reveal({pixels, crop: [left, top, w, h]}, edge) {
    const bytes = pixels.get_data();
    const start = Math.max(0, Math.floor(edge - top - 14));
    const end = Math.min(h, Math.ceil(edge - top + 20));
    bytes.fill(0, 0, start * w * 4);
    for (let x = 0; x < w; x++) {
        // 波纹沿横向走，但每一列的显形量只增不减。
        const wave = 8 * Math.sin((left + x) * .086 + edge * .1);
        for (let y = start; y < end; y++) {
            const i = (y * w + x) * 4;
            if (!bytes[i + 3])
                continue;
            const d = top + y - edge + wave;
            bytes[i + 3] *= clamp(.5 + d / 10);
            const glow = clamp(1 - Math.abs(d - 3) / 8);
            bytes[i] = mix(bytes[i], 255, glow);
            bytes[i + 1] = mix(bytes[i + 1], 201, glow * glow);
            bytes[i + 2] = mix(bytes[i + 2], 188, glow * glow);
        }
    }
    return bytes;
}

// 拎走后从原来那一拍继续，已经开始消散的那件家具不能再从头出现。
export function scatterAmount(cue, amount, elapsed) {
    if (cue === 'Scatter')
        return elapsed ? (Math.round(amount * 30) + elapsed) / 30 : amount;
    return elapsed === undefined ? null : elapsed / 30;
}

// 从整张实物上同时化开，不倒放编织。每片的时刻和飞向由原图位置决定；
// 只改当前帧的副本，跳拍、按住或在另一块屏幕重画都不积累粒子。
export function scatter(pixels, [left, top, w, h], t) {
    const motes = [];
    const step = 8;
    const noise = (x, y) => {
        const seed = Math.sin(13.7 * x + 79.3 * y) * 43758.5453;
        return seed - Math.floor(seed);
    };
    for (let y = 0; y < h; y += step) {
        for (let x = 0; x < w; x += step) {
            const start = noise(x, y);
            const phase = (t - .68 * start) / .32;
            if (phase > 0 && phase < 1 && pixels[4 * (y * w + x) + 3] > 160) {
                const drift = noise(y + 1, x) * 2 - 1;
                // 越靠两侧越向上飘，星屑的光晕也要留在就位空间内。
                const dx = Math.min(28, x, w - x) * phase * drift;
                motes.push([left + x + dx, top + y - phase * (26 + 39 * noise(x + 1, y)),
                    2 + 5 * Math.abs(drift), Math.sin(Math.PI * phase), drift > 0 ? GOLD : SILVER]);
            }
            // 邻近星屑之间连续过渡，木纹沿不规则的亮边蚀开，不留下方块。
            const right = noise(x + step, y);
            const down = noise(x, y + step);
            const corner = noise(x + step, y + step);
            for (let b = y; b < Math.min(y + step, h); b++) {
                const l = mix(start, down, (b - y) / step);
                const r = mix(right, corner, (b - y) / step);
                for (let a = x; a < Math.min(x + step, w); a++) {
                    const i = 4 * (b * w + a);
                    if (!pixels[i + 3])
                        continue;
                    const fade = clamp((t - .68 * mix(l, r, (a - x) / step)) / .22);
                    pixels[i + 3] *= 1 - fade;
                    if (fade > 0 && fade < 1) {
                        const glint = Math.min(1, 2 * fade);
                        pixels[i] = mix(pixels[i], 255, glint);
                        pixels[i + 1] = mix(pixels[i + 1], 190, glint * glint);
                        pixels[i + 2] = mix(pixels[i + 2], 155, glint);
                    }
                }
            }
        }
    }
    return motes;
}

export function stardust(cr, motes) {
    for (const [x, y, size, alpha, color] of motes) {
        if (size > 6.5) {
            light(cr, x, y, 12, .55 * alpha);
            spark(cr, x, y, size * alpha, color, alpha);
        } else {
            cr.setSourceRGBA(...color, alpha);
            cr.arc(x, y, size * .45 * alpha, 0, TAU);
            cr.fill();
        }
    }
}

function weave(cr, {chair, cue, amount: t, edge}) {
    const {legs, seat, back, crown: [x, y]} = chair;
    if (cue === 'Legs') {
        // 从落点分成四股，分别攀上对应的椅腿。
        for (const [i, [a, b]] of legs.entries()) {
            const v = Math.min(b - 5, edge);
            const w = seat[i][0];
            const column = z => mix(a, w, (b - z) / (b - seat[i][1])) + 9 * Math.sin((b - z) * .11);
            const u = column(v);
            cr.moveTo(a, b);
            for (let z = b; z > v; z -= 3)
                cr.lineTo(column(z), z);
            cr.lineTo(u, v);
            thread(cr, .85 - .5 * t);
            light(cr, u, v, 20, .85);
            if (i === 2)
                token(cr, [u, v], .55, t * TAU);
            else
                spark(cr, u, v, 8, i % 2 ? GOLD : SILVER);
        }
    } else if (cue === 'Seat') {
        const l = seat[2][0] - 17;
        const r = seat[1][0] + 9;
        for (const dir of [1, -1]) {
            for (let i = 0; i <= 36; i++)
                cr.lineTo(mix(l, r, i / 36), edge + 9 * dir * Math.sin(TAU * (i / 18 - t)));
            thread(cr, .85);
            spark(cr, mix(l, r, dir === 1 ? t : 1 - t), edge, 10, GOLD);
        }
        // Token 像梭子一样折回左后立柱。
        token(cr, [l + (r - l) * .44 * Math.sin(t * Math.PI), edge], .55, t * TAU);
    } else if (cue === 'Back') {
        const pad = front(chair, 'Back', 0);
        for (const [i, p] of back.entries()) {
            // 沿靠背两侧交叠穿行，越过尖饰后在顶点汇合。
            const post = seat[i + 2][0] - 17;
            const path = z => {
                const u = clamp((pad - z) / (pad - p[1]));
                const base = mix(post, p[0], u);
                const bend = .29 * (1 - Math.cos(u * 2 * TAU));
                return mix(base, x, Math.max(bend, clamp((p[1] - z) / (p[1] - y))));
            };
            const v = Math.max(y, edge);
            const q = path(v);
            for (let z = Math.min(pad, v + 97); z > v; z -= 4)
                cr.lineTo(path(z), z);
            cr.lineTo(q, v);
            thread(cr, .87, [q, v + 97, q, v]);
            cr.moveTo(q, v);
            cr.curveTo(q, v + 19, x, v - 36, x, v);
            thread(cr, .65);
            light(cr, q, v, 26, .9);
            if (i === 0)
                token(cr, [q, v], .58, t * TAU);
            else
                spark(cr, q, v, 11, SILVER);
        }
    } else {
        light(cr, x, y, 43, 1 - t);
        spark(cr, x, y, 17 * (1 - t), GOLD, 1 - t);
        for (const [u, v] of [...back, ...seat])
            spark(cr, u, v - 20 * t, 7, SILVER, 1 - t);
    }
}

export function props(atlas, {rest: {cue, amount}, elapsed}, tip, origin, previous) {
    let spell = null;
    let chair = null;
    const layer = atlas.chair;
    const growing = cue === 'Legs' || cue === 'Seat' || cue === 'Back';
    const edge = growing ? front(layer, cue, amount) : null;
    const fade = scatterAmount(cue, amount, elapsed);
    if (fade >= 1)
        return {chair, spell};
    if (growing || cue === 'Ready' || cue === 'Glow' || cue === 'Scatter') {
        const [cx, cy, width, height] = layer.crop;
        const {x, y, scale} = origin;
        // 按住期间不再复制或上传同一张编织中的纹理，定位仍跟随当前工作区。
        let pixels = !growing ? layer.pixels
            : previous?.edge === edge ? previous.pixels : reveal(layer, edge);
        let motes;
        if (fade !== null) {
            if (previous?.motes && previous.amount === fade) {
                ({pixels, motes} = previous);
            } else {
                if (!growing)
                    pixels = layer.pixels.get_data();
                motes = scatter(pixels, layer.crop, fade);
            }
            spell = {cue: 'Scatter', motes, ...origin};
        }
        chair = {x: x + cx * scale, y: y + cy * scale, width, height, sx: scale, sy: scale,
            reuse: !!atlas.blocks && pixels instanceof Uint8Array,
            edge, pixels, amount: fade ?? amount, motes, opacity: 1};
    }
    if (!spell && (growing || ['Gather', 'Hover', 'Tap', 'Fly', 'Glow'].includes(cue))) {
        const contact = atlas.poses[atlas.clips.Summon[19]].tip;
        spell = {cue, amount, tip, contact, chair: layer, edge, ...origin};
    }
    return {chair, spell};
}

export function drawSpell(cr, spell) {
    if (!spell)
        return;
    cr.save();
    cr.translate(spell.x, spell.y);
    cr.scale(spell.scale, spell.scale);
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setLineCap(Cairo.LineCap.ROUND);
    if (spell.cue === 'Scatter')
        stardust(cr, spell.motes);
    else if (spell.cue === 'Fly')
        fly(cr, spell);
    else if (spell.edge !== null || spell.cue === 'Glow')
        weave(cr, spell);
    else
        charge(cr, spell);
    cr.restore();
}
