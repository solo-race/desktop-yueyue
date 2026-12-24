import Cairo from 'cairo';
import {token, thread, spark, light, mix, GOLD, SILVER, WINE} from './spell.js';

// 桌具是斜侧机位的测试占位，不替代正式的模型和手部接触。全程用脚下原点。
const INK = [.13, .07, .13];
const WOOD = [.29, .13, .11];
const BRASS = [.81, .54, .31];
const PAPER = [1, .94, .83];
const MINT = [.54, .96, .93];
const TAU = 2 * Math.PI;

function fill(cr, color, edge = INK, width = 4) {
    cr.setSourceRGB(...color);
    cr.fillPreserve();
    cr.setSourceRGB(...edge);
    cr.setLineWidth(width);
    cr.stroke();
}

function line(cr, color, width, x, y, u, v) {
    cr.moveTo(x, y);
    cr.lineTo(u, v);
    cr.setSourceRGB(...color);
    cr.setLineWidth(width);
    cr.stroke();
}

function book(cr, {motion, tick}) {
    cr.moveTo(285, 317);
    cr.lineTo(350, 328);
    cr.lineTo(415, 317);
    cr.lineTo(405, 380);
    cr.lineTo(350, 386);
    cr.lineTo(295, 380);
    cr.closePath();
    fill(cr, WINE);
    for (const side of [-1, 1]) {
        cr.moveTo(350, 326);
        cr.relCurveTo(16 * side, -12, 37 * side, -13, 58 * side, -13);
        cr.lineTo(350 + 49 * side, 371);
        cr.relCurveTo(-18 * side, 0, -38 * side, 1, -49 * side, 9);
        cr.closePath();
        fill(cr, PAPER, WOOD, 3);
        for (let i = 0; i < 4; i++)
            line(cr, [.62, .42, .4], 3, 350 + side * 10, 337 + 9 * i,
                350 + side * (i === 3 ? 30 : 42), 330 + 9 * i);
    }
    line(cr, WINE, 5, 383, 315, 380, 342);
    // 夹页到落页之间才提示过脊，不在这里翻动纸张或手腕。
    if (motion === 'TurnPage' && tick >= 24 && tick < 84) {
        const t = (tick - 24) / 60;
        const x = mix(400, 300, t);
        const a = Math.sin(Math.PI * t);
        light(cr, x, 342, 31, a);
        cr.moveTo(x, 369);
        cr.curveTo(x + 5, 353, x + 10, 325, x, 313 - 12 * a);
        thread(cr, a);
        spark(cr, x, 313 - 12 * a, 10, GOLD, a);
    }
}

function computer(cr, {motion, tick}) {
    line(cr, INK, 13, 367, 346, 369, 369);
    line(cr, INK, 10, 344, 370, 398, 370);
    cr.rectangle(309, 265, 112, 87);
    fill(cr, [.26, .21, .32]);
    cr.rectangle(315, 271, 100, 73);
    fill(cr, [.11, .19, .27], SILVER, 2);
    // 固定色条，不取任何真实屏幕或键盘内容。
    for (let i = 0; i < 5; i++) {
        const x = i % 3 === 0 ? 325 : 336;
        line(cr, i % 3 === 0 ? GOLD : MINT, 4, x, 284 + 11 * i, x + 34 + (i % 2) * 21, 284 + 11 * i);
    }
    if (motion === 'Review')
        spark(cr, 399, 329, 11, SILVER, Math.sin(Math.PI * tick / 84));
    cr.rectangle(280, 368, 99, 18);
    fill(cr, INK);
    for (let row = 0; row < 2; row++) {
        for (let i = 0; i < 7; i++) {
            const x = 288 + 13 * i;
            const y = 373 + row * 8;
            line(cr, SILVER, 4, x, y, x + 6, y);
        }
    }
    cr.arc(401, 380, 9, 0, TAU);
    fill(cr, SILVER);
    if (motion === 'Type') {
        const key = Math.floor(tick / 24);
        const x = 291 + (key * 3 % 7) * 13;
        const y = 373 + key % 2 * 8;
        const a = Math.max(0, 1 - Math.abs(tick % 24 - 8) / 8);
        light(cr, x, y, 17, a);
        spark(cr, x, y, 8, GOLD, a);
    }
}

function relay(cr, [x, y], t) {
    // 取三次曲线的前 t 段，引线和 Token 始终同点。
    const segment = (a, b, c, d) => {
        const p = mix(a, b, t);
        const q = mix(b, c, t);
        const r = mix(p, q, t);
        return [p, r, mix(r, mix(q, mix(c, d, t), t), t)];
    };
    const [a, b, u] = segment(x, 345, 433, 408);
    const [c, d, v] = segment(y, 85, 255, 549);
    cr.moveTo(x, y);
    cr.curveTo(a, c, b, d, u, v);
    thread(cr, Math.sin(Math.PI * t));
    spark(cr, x, y, 12, GOLD, Math.sin(Math.PI * t));
    token(cr, [u, v], .57 * Math.min(1, 4 * t), t * TAU);
}

function table(cr, {cue, amount: t}) {
    // 桌脚向上、桌板从右向左。撤物时同一进度反向采样。
    const y = cue === 'Legs' ? mix(549, 393, t) : 393;
    for (const x of [303, 408]) {
        cr.moveTo(x - 4, 550);
        cr.lineTo(x - 8, y);
        cr.lineTo(x + 8, y);
        cr.lineTo(x + 4, 550);
        cr.closePath();
        fill(cr, WOOD);
        line(cr, INK, 8, x - 4, 550, x + 4, 550);
        line(cr, BRASS, 3, x - 4, 547, x + 4, 547);
        if (y < 413)
            line(cr, BRASS, 3, x - 7, 413, x + 7, 413);
        if (cue === 'Legs') {
            for (let v = 549; v >= y; v -= 3)
                cr.lineTo(x + 8 * Math.sin((549 - v) / 8), v);
            thread(cr, .8);
            spark(cr, x, y, 9, SILVER);
        }
    }
    if (cue === 'Legs') {
        token(cr, [408, y], .57, t * TAU);
        return;
    }
    const left = cue === 'Top' ? mix(430, 253, t) : 253;
    cr.rectangle(left, 368, 430 - left, 34);
    fill(cr, WOOD);
    line(cr, BRASS, 3, left, 392, 430, 392);
    if (left < 345)
        spark(cr, 355, 392, 9, GOLD);
    if (cue === 'Top') {
        for (let x = left; x <= 430; x += 3)
            cr.lineTo(x, 383 + 9 * Math.sin((x - left) / 9));
        thread(cr, .8);
        token(cr, [mix(408, 350, t), 390 - 15 * Math.sin(Math.PI * t)], .57, t * TAU);
    }
}

export function drawDesk(cr, desk) {
    const {cue, amount: t, motion, tick} = desk;
    cr.save();
    cr.translate(desk.x, desk.y);
    cr.scale(desk.scale, desk.scale);
    cr.rectangle(0, 0, 448, 562);
    cr.clip(); // 桌脚的余光也不越过落脚线。
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setLineCap(Cairo.LineCap.ROUND);
    if (cue === 'Relay') {
        relay(cr, desk.crown, t);
    } else {
        table(cr, desk);
        if (cue === 'Item' || cue === 'Glow' || cue === 'Ready') {
            const reading = desk.item === 'Book';
            const top = reading ? 309 : 261;
            const y = cue === 'Item' ? mix(391, top, t) : top;
            if (cue === 'Item') {
                cr.save();
                cr.rectangle(250, y, 185, 395 - y);
                cr.clip();
            }
            if (reading)
                book(cr, desk);
            else
                computer(cr, desk);
            if (cue === 'Item') {
                cr.restore();
                cr.moveTo(288, y);
                cr.curveTo(322, y - 22, 380, y + 22, 417, y);
                thread(cr, 1);
                token(cr, [350 + 52 * Math.sin(t * TAU), y], .57, t * TAU);
            } else if (cue === 'Glow') {
                light(cr, 350, y, 36, 1 - t);
                spark(cr, 350, y, 17, GOLD, 1 - t);
            }
        }
    }
    if (motion === 'Extend' || motion === 'Hold' || motion === 'Relax') {
        // 仅提示舒展的节律，身体仍用原来的垂手站姿。
        const a = motion === 'Hold' ? 1 : motion === 'Extend' ? tick / 60 : 1 - tick / 60;
        for (const x of [106, 366]) {
            cr.moveTo(x, 225);
            cr.relCurveTo(x < 216 ? -25 : 25, -36 * a, 0, -73 * a, 0, -94 * a);
            thread(cr, .72 * a);
            spark(cr, x, 225 - 94 * a, 13, GOLD, a);
        }
    }
    cr.restore();
}
