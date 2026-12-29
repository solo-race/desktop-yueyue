import Cairo from 'cairo';
import GLib from 'gi://GLib';
import {PLATES, Surface} from './atlas.js';
import {token, thread, spark, light, mix, reveal, scatter, scatterAmount, stardust, GOLD, SILVER} from './spell.js';

const TAU = 2 * Math.PI;
// 顺裙片的 79–90 帧同姿。略过停留，但保留腕部经过裙边、髋部抬升和伸膝的中间姿。
const RISE = [79, 64, 59, 54, 50, 46, 42, 38, 34, 30, 26, 21, 16, 10, 5, 1];
const RISE_TICKS = 22;

// 俯视图的近侧椅脚略高于鞋底，桌脚更低。只在载入时调整座面或横档以下，
// 以实际脚位而非透明裁幅对齐。编织银线和消散星屑也沿用投影后的脚位与像素。
export function groundLegs(model, floor) {
    const [left, top, width, height] = model.crop;
    const lowest = points => Math.max(...points.map(([, y]) => y));
    const rail = Math.ceil(lowest(model.rail ?? model.seat));
    const scale = (floor - rail) / (lowest(model.legs) - rail);
    const legs = model.legs.map(([x, y]) => [x, rail + (y - rail) * scale]);
    const crop = [left, top, width, Math.max(height, floor - top + 1)];
    const grounded = {...model, legs, crop};
    const stride = width * 4;
    for (const name of model.rail ? PLATES : ['pixels']) {
        const raw = model[name].get_data();
        const pixels = new Uint8Array(crop[3] * stride);
        pixels.set(raw.subarray(0, (rail - top) * stride));
        for (let y = rail; y < floor; y++) {
            const source = rail + (y + .5 - rail) / scale - .5;
            const src = (Math.floor(source) - top) * stride;
            const dst = (y - top) * stride;
            pixels.set(raw.subarray(src, src + stride), dst);
            blend(pixels.subarray(dst, dst + stride), raw.subarray(src + stride, src + 2 * stride),
                source - Math.floor(source));
        }
        grounded[name] = GLib.Bytes.new(pixels);
    }
    return grounded;
}

function reachFrame(motion, n) {
    return motion === 'Reach' ? n : motion === 'Release' ? 30 - n : 30;
}

// 被拎离桌面：第一拍沿用刚才的身体，不带桌具和按键遮挡。若已扶桌或抬头，
// 在收臂前就近走回这只手的起点。不靠上一张纹理续播。
export function withdraw({origin, elapsed}) {
    const book = origin.kind === 'Bookmark';
    if (!book && origin.kind !== 'HandsOff')
        return {lead: 0, pose: elapsed === 0 ? origin : null}; // 微笑、点头没有挪动指腹
    const n = origin.tick >> 1;
    // 夹页第 22 帧、离键第 25 帧已经到位，略过停留。已向回转则不再倒走。
    const returning = n >= (book ? 38 : 52);
    const start = returning ? n : Math.min(n, book ? 22 : 25);
    const end = returning ? (book ? 61 : 93) : 0;
    const count = Math.ceil(Math.abs(end - start) / (book ? 5 : 7));
    const close = origin.shake >= 15 && origin.shake <= 168 ? 1 : 0;
    const lead = close + count;
    if (!elapsed)
        return {lead, pose: origin};
    if (elapsed <= close) // 空洞眼先在原片 176 帧的闭眼姿交还正常眼
        return {lead, pose: {...origin, shake: 169}};
    if (elapsed >= lead)
        return {lead, pose: null};
    const tick = 2 * Math.round(mix(start, end, (elapsed - close) / count));
    return {lead, pose: {...origin, tick, shake: 0}};
}

// 从姿态接口取局部 60 Hz 拍，不能用边界可能被跳过的 activity 或宿主时间。
// 两种伸手片都以 Sit:90 开始，以各自循环的第一个姿势结束。
export function deskPose(clips, {desk, deskExit}, lead = 0) {
    const {motion: action, tick, source} = deskExit ?? desk;
    // 最后一次翻动由同一只手合上封面。真拎走时也从相同的手势脱离。
    const motion = action === 'CloseBook' ? 'TurnPage' : action;
    const elapsed = deskExit ? Math.max(0, deskExit.elapsed - lead) : 0;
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
    // 过脊、抬头时先就近收回到循环接缝，再反向收手，接回原换脚片。
    if (elapsed >= RISE_TICKS - lead)
        return null;
    let close = 0;
    if (motion === 'TurnPage' && n) {
        // 跨过书脊的手不直接跳回书角，经夹页或松指姿再回到扶书姿。
        const path = n < 30 ? [25, 21, 16].filter(i => i < n) : [48, 53, 56].filter(i => i > n);
        close = path.length + 1;
        if (elapsed < close)
            return clips.TurnPage[path[elapsed - 1]];
    } else if (motion === 'Review') {
        close = Math.ceil(Math.min(n, 42 - n) / 10);
        if (elapsed < close)
            return clips.Review[Math.round(mix(n, n < 21 ? 0 : 42, elapsed / close))];
    }
    // 普通撤腕给足六拍；回望或摇头已用去一部分时间，仍给伸腿留出至少九拍。
    const arms = Math.min(Math.ceil(hand / 5), RISE_TICKS - lead - close - 9);
    const lap = close + arms;
    if (arms && elapsed <= lap)
        return reach[Math.round(hand * (lap - elapsed) / arms)];
    const u = (RISE.length - 1) * (elapsed - lap) / (RISE_TICKS - lead - lap);
    const i = Math.floor(u);
    const sit = Math.round(mix(RISE[i], RISE[i + 1], u - i));
    return clips.Sit[sit - 1];
}

function contact({crop: [x, y, w]}, plate, patch, {motion, tick}) {
    // 完整身体在后。替换前景对应的 RGBA（包括透明处），再由宿主一起缩放；
    // 否则静止的纸面和键帽仍然会挡住指腹。
    const src = patch.get_data();
    // 36 拍开始有接触片，指尖尚未碰到物品。先让投影随手腕落下，
    // 50 拍起完整替换，早于第一处手指遮挡。收手时同路返回。
    const weight = Math.min(1, (reachFrame(motion, Math.floor(tick / 2)) - 17) / 8);
    const surface = new Surface(plate, w, [96 - x, 304 - y, 208, 80]);
    surface.patch = weight === 1 ? src : blend(surface.region, src, weight);
    return surface;
}

// 两张片含同一张桌。按预乘透明度混合，不叠画两遍桌脚或接触阴影。
function blend(pixels, other, t, start = 0, end = pixels.length) {
    for (let i = start; i < end; i += 4) {
        const a = pixels[i + 3] * (1 - t);
        const b = other[i + 3] * t;
        pixels[i + 3] = Math.round(a + b);
        if (!a && !b)
            continue;
        for (let j = i; j < i + 3; j++)
            pixels[j] = Math.round((a * pixels[j] + b * other[j]) / (a + b));
    }
    return pixels;
}

// 最后一页连同封板一起过脊。用原翻页裁片的轮廓、捏角和指缝，不另画一张
// 穿过手的矩形。只在摊开的书下面露出空桌；右侧另一本书始终不动。
function closeBook({Desk, crop: [cx, cy, w]}, pixels, tick) {
    const ramp = (start, end, value = tick) => Math.min(1, Math.max(0, (value - start) / (end - start)));
    const lift = ramp(24, 48);
    const land = ramp(60, 76);
    const cloth = ramp(20, 36);
    if (!cloth)
        return pixels;
    const empty = Desk.get_data();
    const corner = 1 - ramp(96, 106);
    for (let y = 304; y < 362; y++) {
        // 书脊从远端 (220,350) 斜向近端 (250,355)，露出桌面的边缘跟着手移动。
        const spine = mix(220, 250, ramp(350, 355, y));
        const edge = mix(176, spine + 4, lift);
        for (let x = 176; x < 294; x++) {
            const i = 4 * ((y - cy) * w + x - cx);
            const onBook = x >= 220 && x <= 288;
            // 书衣随原片的明暗和印花。让夹住的一角和远沿保持相连，松指后才放平。
            if (y < 348 || (onBook && y < 351)) {
                pixels[i] *= 1 - .34 * cloth;
                pixels[i + 1] *= 1 - .7 * cloth;
                pixels[i + 2] *= 1 - .53 * cloth;
                if (y < 348)
                    pixels[i + 3] *= corner;
                continue;
            }
            const t = x < spine ? Math.max(land, ramp(x, x + 4, edge)) : land;
            if (!t)
                continue;
            // 取右侧相距 94 px 的合订本，书底不动，近沿压低三行接上原片指腹。
            const rim = 355 - Math.max((250 - x) * .12, (x - 250) * .04);
            if (onBook && y < rim + 6) {
                const row = Math.floor((362 - y) / 3);
                const src = i + (94 - row * w) * 4;
                for (let k = 0; k < 4; k++)
                    empty[i + k] = pixels[src + k];
                empty[i + 3] = Math.min(empty[i + 3], pixels[i + 3]);
                if (y < rim) {
                    empty[i] *= .84;
                    empty[i + 1] *= .57;
                    empty[i + 2] *= .7;
                }
            } else if (empty[i + 3]) {
                // 保留身体投在桌沿的阴影，取书下方同一列的光照。
                const j = i + (362 - y) * w * 4;
                for (let k = 0; k < 3; k++)
                    empty[i + k] = Math.max(0, empty[i + k] + pixels[j + k] - empty[j + k]);
            }
            blend(pixels, empty, t * ramp(176, 183, x) * ramp(294, 288, x), i, i + 4);
        }
    }
    return pixels;
}

export function furniture(atlas, {desk, elapsed}, patch, origin, previous) {
    const {item, cue, amount} = desk;
    const fade = scatterAmount(cue, amount, elapsed);
    if (item === 'None' || fade >= 1 || (cue === 'Relay' && fade !== null))
        return null;
    const model = atlas.desk;
    const result = {...desk, ...origin, model, crown: atlas.chair.crown};
    if (cue === 'Relay')
        return result;

    const [cx, cy, width, height] = model.crop;
    const {x, y, scale} = origin;
    const rail = model.rail[0][1];
    const edge = cue === 'Legs' ? mix(model.legs[0][1] + 16, rail, amount)
        : cue === 'Top' ? mix(rail, model.top[1] - 30, amount) : null;
    const cover = item === 'Book' && (desk.motion === 'Release' || cue === 'Scatter') ? 120
        : desk.motion === 'CloseBook' ? desk.tick & ~1 : 0;
    let pixels, surface;
    if (previous?.item === item && previous.cue === cue && previous.amount === amount &&
        previous.patch === patch && previous.cover === cover) {
        surface = previous.layer.surface;
        if (!surface)
            pixels = previous.layer.pixels;
        result.motes = previous.motes;
    } else if (edge !== null) {
        pixels = reveal({pixels: model.Desk, crop: model.crop}, edge);
    } else if (cue === 'Item') {
        pixels = amount === 0 ? model.Desk : amount === 1 ? model[item]
            : blend(model.Desk.get_data(), model[item].get_data(), amount);
    } else if (atlas.blocks && patch && !cover && cue !== 'Scatter') {
        surface = contact(model, model[item], patch, desk);
    } else {
        pixels = patch ? contact(model, model[item], patch, desk).pixels
            : cover || cue === 'Scatter' ? model[item].get_data() : model[item];
        if (cover)
            pixels = closeBook(model, pixels, cover);
    }
    if (fade !== null && !result.motes) {
        // 保留已织出的桌腿、桌面或书衣，不补齐还未出现的部分，不再切出指缝。
        if (!(pixels instanceof Uint8Array))
            pixels = pixels.get_data();
        result.cue = 'Scatter';
        result.amount = fade;
        result.motes = scatter(pixels, model.crop, fade);
    }
    result.cover = cover;
    result.edge = edge;
    result.patch = patch;
    result.layer = {x: x + cx * scale, y: y + cy * scale,
        sx: scale, sy: scale, width, height, surface, reuse: !!atlas.blocks && pixels instanceof Uint8Array,
        get pixels() { return surface ? surface.pixels : pixels; }};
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

// 引线、前景和指腹接触裁片都只用身体原图坐标，不再为顺裙移动桌沿。
export function drawDesk(cr, desk) {
    if (!desk || desk.cue === 'Ready')
        return;
    const {cue, amount: t, model, edge} = desk;
    const {legs, rail, top: [x, y]} = model;
    cr.save();
    cr.translate(desk.x, desk.y);
    cr.scale(desk.scale, desk.scale);
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setLineCap(Cairo.LineCap.ROUND);
    if (cue === 'Scatter') {
        stardust(cr, desk.motes);
    } else if (cue === 'Relay') {
        relay(cr, desk.crown, legs[3], t);
    } else if (cue === 'Legs') {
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
