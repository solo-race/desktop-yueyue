import Cairo from 'cairo';
import {token, thread, spark, light, mix, reveal, GOLD, SILVER} from './spell.js';

const TAU = 2 * Math.PI;
// 离座按原顺裙的一基帧号，79–90 同姿。指尖转得快的地方多留几拍。
const RISE = [79, 55, 52, 41, 35, 27, 19, 15, 1];

function reachFrame(motion, n) {
    return motion === 'Reach' ? n : motion === 'Release' ? 30 - n : 30;
}

// 从姿态接口取局部 60 Hz 拍，不能用边界可能被跳过的 activity 或宿主时间。
// 两种伸手片都以 Sit:90 开始，以各自循环的第一个姿势结束。
export function deskPose(clips, {desk, deskExit}) {
    const {motion, tick, source, elapsed} = deskExit ?? desk;
    if (motion === 'None')
        return null;
    const n = Math.floor(tick / 2);
    if (motion === 'Extend' || motion === 'Hold' || motion === 'Relax') {
        // 脱离首拍之后用模拟和支撑脚对齐的 unfold 落臂、换脚。
        if (elapsed)
            return null;
        return clips.Stretch[n + (motion === 'Hold' ? 30 : motion === 'Relax' ? 60 : 0)];
    }

    const book = deskExit ? source === 'Reading' : desk.item === 'Book';
    const reach = book ? clips.BookReach : clips.ComputerReach;
    const hand = reachFrame(motion, n);
    if (!elapsed) {
        if (motion === 'TurnPage' || motion === 'Review')
            return clips[motion][n];
        if (motion === 'Type')
            return clips.Type[n % 48];
        return reach[hand]; // Scan、Reach、Release
    }

    // 脱离第 0 拍仍是上面的原姿。随后只用身体片，纸页、按键和召唤不重放。
    // 过脊、抬头时先就近收回到循环接缝，再反向收手，18 拍接回原换脚片。
    if (elapsed >= 18)
        return null;
    let close = 0;
    if (motion === 'TurnPage' && n) {
        // 跨过书脊的手不直接跳回书角，经夹页或松指姿再回到扶书姿。
        const path = n < 30 ? [25, 21].filter(i => i < n) : [53, 56].filter(i => i > n);
        close = path.length + 1;
        if (elapsed < close)
            return clips.TurnPage[path[elapsed - 1]];
    } else if (motion === 'Review') {
        close = Math.ceil(Math.min(n, 42 - n) / 10);
        if (elapsed < close)
            return clips.Review[Math.round(mix(n, n < 21 ? 0 : 42, elapsed / close))];
    }
    const arms = Math.ceil(4 * hand / 30);
    const lap = close + arms;
    if (arms && elapsed <= lap)
        return reach[Math.round(hand * (lap - elapsed) / arms)];
    const u = (RISE.length - 1) * (elapsed - lap) / (18 - lap);
    const i = Math.floor(u);
    const sit = Math.round(mix(RISE[i], RISE[i + 1], u - i));
    return clips.Sit[sit - 1];
}

// 和实模相同的两段让位：顺裙时避开裙撑，抬腕后才把桌沿收到身前。
function retreat({clip, frame}, {motion, tick}) {
    if (clip !== 'Sit')
        return 1;
    const ease = (a, b, x) => {
        const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
        return t * t * (3 - 2 * t);
    };
    const hand = motion === 'None' ? 0 : 2 * reachFrame(motion, Math.floor(tick / 2));
    return .7 * ease(76, 40, frame) + .3 * ease(36, 20, hand);
}

function contact({crop: [x, y, w]}, plate, patch, {motion, tick}) {
    // 完整身体在后。替换前景对应的 RGBA（包括透明处），再由宿主一起缩放；
    // 否则静止的纸面和键帽仍然会挡住指腹。
    const pixels = plate.get_data();
    const src = patch.get_data();
    // 36 拍桌沿停下，指尖尚未碰到物品。先让投影随手腕落下，
    // 50 拍起完整替换，早于第一处手指遮挡。收手时同路返回。
    const weight = Math.min(1, (reachFrame(motion, Math.floor(tick / 2)) - 17) / 8);
    for (let row = 0; row < 80; row++) {
        const i = row * 208 * 4;
        const dst = ((304 - y + row) * w + 96 - x) * 4;
        const line = src.subarray(i, i + 208 * 4);
        if (weight === 1)
            pixels.set(line, dst);
        else
            blend(pixels.subarray(dst, dst + line.length), line, weight);
    }
    return pixels;
}

// 两张片含同一张桌。按预乘透明度混合，不叠画两遍桌脚或接触阴影。
function blend(pixels, other, t) {
    for (let i = 0; i < pixels.length; i += 4) {
        const a = pixels[i + 3] * (1 - t);
        const b = other[i + 3] * t;
        if (!a && !b)
            continue;
        for (let j = i; j < i + 3; j++)
            pixels[j] = Math.round((a * pixels[j] + b * other[j]) / (a + b));
        pixels[i + 3] = Math.round(a + b);
    }
    return pixels;
}

export function furniture(atlas, {desk, rest}, patch, origin, previous) {
    const {item, cue, amount} = desk;
    if (item === 'None')
        return null;
    const model = atlas.desk;
    const away = retreat(rest, desk);
    const dx = away * model.slide[0];
    const dy = away * model.slide[1];
    const result = {...desk, ...origin, dx, dy, model, crown: atlas.chair.crown};
    if (cue === 'Relay')
        return result;

    const [cx, cy, width, height] = model.crop;
    const {x, y, scale} = origin;
    const rail = model.rail[0][1];
    const edge = cue === 'Legs' ? mix(model.legs[0][1] + 16, rail, amount)
        : cue === 'Top' ? mix(rail, model.top[1] - 30, amount) : null;
    let pixels;
    if (previous?.item === item && previous.cue === cue && previous.amount === amount &&
        previous.patch === patch) {
        pixels = previous.layer.pixels;
    } else if (edge !== null) {
        pixels = reveal({pixels: model.Desk, crop: model.crop}, edge);
    } else if (cue === 'Item') {
        pixels = amount === 0 ? model.Desk : amount === 1 ? model[item]
            : blend(model.Desk.get_data(), model[item].get_data(), amount);
    } else {
        pixels = patch ? contact(model, model[item], patch, desk) : model[item];
    }
    result.edge = edge;
    result.patch = patch;
    result.layer = {x: x + (dx + cx) * scale, y: y + (dy + cy) * scale,
        sx: scale, sy: scale, width, height, pixels};
    return result;
}

function relay(cr, [x, y], [u, v], t) {
    // 从椅冠绕过脸侧，经裙摆下缘落到右后脚。引线和 Token 共用一条曲线。
    const at = f => {
        const s = 1 - f;
        return [s ** 3 * x + 3 * s * f * (s * 65 + f * 552) + f ** 3 * u,
            s ** 3 * y + 3 * s * f * (s * 425 + f * 440) + f ** 3 * v];
    };
    cr.moveTo(x, y);
    for (let i = 1; i <= 24; i++)
        cr.lineTo(...at(t * i / 24));
    thread(cr, Math.sin(Math.PI * t));
    spark(cr, x, y, 12, GOLD, Math.sin(Math.PI * t));
    token(cr, at(t), .55 * Math.min(1, 4 * t), t * TAU);
}

// 前景只接力编织和回收。坐稳后不画虚拟键光、纸页或伸腰标记。
export function drawDesk(cr, desk) {
    if (!desk || desk.cue === 'Ready')
        return;
    const {cue, amount: t, model, edge, dx, dy} = desk;
    const {legs, rail, top: [x, y]} = model;
    cr.save();
    cr.translate(desk.x, desk.y);
    cr.scale(desk.scale, desk.scale);
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setLineCap(Cairo.LineCap.ROUND);
    if (cue === 'Relay') {
        relay(cr, desk.crown, [legs[3][0] + dx, legs[3][1] + dy], t);
    }
    cr.translate(dx, dy);
    if (cue === 'Legs') {
        for (const [i, [a, b]] of legs.entries()) {
            const v = Math.min(b, edge);
            const column = z => mix(a, rail[i][0], (b - z) / (b - rail[i][1])) +
                7 * Math.sin((b - z) * .1);
            if (v < b) {
                // 圆头带一圈薄晕，从脚底上方两像素起笔，避免近侧光晕被底缘切掉。
                cr.moveTo(a, Math.max(v, b - 2));
                for (let z = b - 3; z > v; z -= 3)
                    cr.lineTo(column(z), z);
                cr.lineTo(column(v), v);
                thread(cr, .8 - .5 * t);
                spark(cr, column(v), v, Math.min(9, b - v), SILVER);
            }
            if (i === 3)
                token(cr, [column(v), v], .55, t * TAU);
        }
    } else if (cue === 'Top') {
        const l = rail[2][0] - 12;
        const r = rail[1][0] + 12;
        for (const sign of [-1, 1]) {
            for (let j = 0; j <= 40; j++)
                cr.lineTo(mix(l, r, j / 40), edge + sign * 8 * Math.sin(TAU * (j / 20 - t)));
            thread(cr, .8);
        }
        token(cr, [mix(rail[3][0], x, t), mix(rail[0][1], y, t)], .55, t * TAU);
    } else if (cue === 'Item' || cue === 'Glow') {
        const [a, b] = desk.item === 'Book' ? model.book : model.computer;
        if (cue === 'Item') {
            const h = Math.sin(Math.PI * t);
            const u = mix(x, a, t);
            const v = mix(y, b, t) - 28 * h;
            cr.moveTo(x, y);
            cr.curveTo(x + 40, y - 26, u - 40, v + 16, u, v);
            thread(cr, h);
            token(cr, [u, v], .55 * Math.min(1, 4 * (1 - t)), t * TAU);
        } else {
            light(cr, a, b, 37, 1 - t);
            spark(cr, a, b, 15, GOLD, 1 - t);
        }
    }
    cr.restore();
}
