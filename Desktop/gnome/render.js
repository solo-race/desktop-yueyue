import {Atlas, CYCLE} from './atlas.js';
import {drawTail} from './tail.js';
import {props, drawSpell} from './spell.js';
import {deskPose, withdraw, furniture, drawDesk, groundLegs} from './desk.js';

// 父节点固定在整数逻辑像素；纹理、尾根和拾取共享同一套亚像素坐标。
export const WIDTH = 416;
export const HEIGHT = 288;
export const FOOT_X = 208;
export const FOOT_Y = 272;
const GROUND = 562;
const PX = 240 / 510;
const STRIDE = 950 * Math.sin(75 * Math.PI / 180) * 576 / 2120 * PX;

function sample({clips, poses}, body, {clip, direction, phase}) {
    // 顺裙片的帧号从 1 开始，转身衔接则从共用的正面站姿（0）开始。
    // 按住时 activity 已经是 Held，仍以模拟保留的动作帧为准。
    if (body.clip === 'Sit')
        return [clips.Sit[body.frame - 1], 0];
    if (body.clip === 'Align' || body.clip === 'Summon' || body.clip === 'Stretch')
        return [clips[body.clip][body.frame], 0];
    if (clip === 'Front')
        return [clips.Front[0], 0];

    const track = clips[direction][clip];
    if (clip !== 'Stride')
        return [track[Math.round(phase * (track.length - 1))], 0];

    // 起停阶段的整帧间距不相等。最后一张之后的邻点是下一圈的第 0 张。
    const ticks = clips.StrideTicks;
    const tick = phase * CYCLE;
    let n = 0;
    while (n < ticks.length && tick >= (ticks[n] + (ticks[n + 1] ?? CYCLE)) / 2)
        n++;
    // 挪动后下一步不一定踩在整拍上。双支撑边界只取双脚落地的一侧；
    // 用姿态而不是 contact 判定，按住时接触为 None，但身体应保持不变。
    const both = (phase >= .2 && phase <= .3) || (phase >= .7 && phase <= .8);
    if (both && poses[track[n]].soles.some(sole => sole[2] > 0))
        n += Math.sign(tick - ticks[n]);

    // 支撑脚在原图里相对身体向后退。补足选图造成的位移差值，
    // 再回绕索引，避免过零时跳一整步。不改变模拟位置或下一帧的相位。
    const distance = (ticks[n] ?? CYCLE) / CYCLE;
    return [track[n % track.length], direction * (distance - phase) * STRIDE];
}

function expression({blink, eyeSide, dragLook, desk}) {
    if (blink >= .8)
        return 'blink';
    // 转身后只能用该姿态自己的眼睑。读写时仍按原页、键位扫视。
    if (blink >= .3 || dragLook !== 'None' && desk.motion === 'None')
        return 'half';
    return eyeSide < 0 ? 'left' : eyeSide > 0 ? 'right' : '';
}

// 只有起势、收臂的这几张睁眼姿和站姿近乎正面。以原画布上眼角的
// 位移对齐，保留各帧的开合程度；侧脸、挣扎和脱力直接用原片。
const tugEyes = [[0, 0], [0, 0], [-1, 0], [-2, 0, true]];
const releaseEyes = [[-4, 2, true], [-2, 1, true], [-1, 1], [0, 0]];

function dragEyes({clips, reactions}, id, reacting, {dragLook, blink}) {
    if (dragLook === 'None')
        return null;
    const {Tug, Release, 'Fold:1:Shake': shake} = reactions.clips;
    const eyes = reacting ? tugEyes[Tug.indexOf(id)] ?? releaseEyes[Release.indexOf(id) - 7]
        : id === clips.Front[0] && blink < .8 && [0, 0];
    if (!eyes)
        return null;
    const [dx, dy, half] = eyes;
    // 若收臂时恰好消气，合眼不能被原片里睁眼的最后几拍打断。
    if (blink >= .8)
        return {source: Tug[4], shift: -3, dx, dy};
    if (dragLook === 'Hollow') {
        const narrow = half || blink >= .3;
        return {source: narrow ? shake[76] : shake[36], shift: narrow ? -2 : 0, dx, dy};
    }
    // 普通姿态自带半闭眼。反应片只在快要完全睁眼时借用起势的半闭眼。
    return reacting && !half ? {source: Tug[3], shift: -2, dx, dy} : null;
}

function headSample(clips, id, {gesture: {cue, amount}, blink}) {
    if (cue === 'None')
        return null;
    // 先选准支撑脚，再取这一拍的转头片。不能重算相位或借用相邻步的肩膀。
    const track = clips[cue === 'Glance' ? `Glance:${id}` : cue];
    // 抬头、歪头、浅笑到位后另有半闭和全闭两张；浅笑眨眼时嘴角不动。
    const lids = cue !== 'Bow' && cue !== 'Glance';
    const peak = track.length - (lids ? 2 : 0);
    let n = Math.round(amount * peak);
    if (lids && n === peak)
        n += blink >= .8 ? 2 : blink >= .3 ? 1 : 0;
    return n ? track[n - 1] : null;
}

function suspended(clips, {tick, effort, sway, trail}, elapsed = 0) {
    const f = Math.floor(tick / 2);
    const roll = -7 * Math.PI / 180 * sway.x;
    // 起势中松手就近退回。已经悬空则固定最后的手脚相位，边落边卸力，
    // 到脱力正中姿才眨眼收臂。松手当拍的图和肩角都与手中相同。
    if (f < clips.Tug.length)
        return [clips.Tug[f - elapsed], 0, roll * effort * (elapsed ? 1 - elapsed / f : 1)];
    if (elapsed >= 6)
        return [clips.Release[elapsed - 6], 0, 0];
    const remaining = 1 - elapsed / 6;
    const level = Math.round((6 - elapsed) * effort);
    if (level) {
        // 再次猛拽沿用这一手的挣扎节拍，不从刚拎起的姿态重播。
        const track = clips[`Struggle:${level}`];
        return [track[f % track.length], 0, roll * remaining];
    }
    // 脱力后没有循环动作。衣摆与脚尖只随实际拖动的滞后量偏移。
    const weight = Math.max(0, 1 - 12 * effort) * remaining;
    const ix = Math.max(-4, Math.min(4, Math.round(8 * weight * trail)));
    const iy = Math.max(-2, Math.min(2, Math.round(10 * weight * sway.y)));
    return [clips.Limp[(iy + 2) * 9 + ix + 4], 0, roll * remaining];
}

// 抱胸、回望被拎走时只收身体。首拍保留抓点下的实姿，空瞳先交给闭眼帧；
// 后续可直接按 elapsed 取样，丢帧或半空再抓都不重播警告。
function withdrawGrip({origin, elapsed, walk, arrived}) {
    const {kind, tick, shake} = origin;
    if (!elapsed || (kind !== 'LookBack' && kind !== 'Fold'))
        return {reaction: origin};
    // 原片 171、176 帧完全闭眼。连续两拍，30 Hz 上报也能看到交接。
    const close = shake >= 15 && shake <= 168 ? 2 : 0;
    if (elapsed <= close)
        return {reaction: {...origin, shake: elapsed === 1 ? Math.max(159, shake) : 169}};
    const at = n => ({reaction: {...origin, tick: Math.round(n), shake: 0}});
    if (!walk) {
        // 手还在升起就近退回。已经交叉则略过停留，给手腕下落最快的后半程多留几拍。
        const start = Math.max(tick, 104);
        const u = (elapsed - close) / (16 - close);
        return at(tick < 40 ? tick * (1 - u) : start + (204 - start) * u * (1.5 - .5 * u));
    }

    // 终点只收目光；途中先撤回错开的脚，再接同向转正。离地后不再累计步幅。
    const turn = arrived ? 7 : 9;
    if (elapsed >= turn)
        return {travel: {...walk, clip: 'TurnIn', phase: (elapsed - turn) / (22 - turn)}};
    const u = (elapsed - close) / (7 - close);
    if (arrived) {
        const start = Math.max(tick, 86);
        return at(tick < 34 ? tick * (1 - u) : start + (119 - start) * u);
    }
    if (elapsed >= 7)
        return {travel: {...walk, clip: 'PlantLeft', phase: (elapsed - 7) / 2}};
    if (tick >= 124) {
        // 已迈出第一步：从同一只脚、同一相位收回，逐步消去斜跨的肩心偏移。
        const weight = (7 - elapsed) / 6;
        return {travel: {...walk, phase: walk.phase * weight}, weight};
    }
    if (tick >= 108 && elapsed === 1)
        return at(Math.min(tick, 112)); // 还在抬脚，先放低鞋尖，再收回到过脚位。
    return at(12 + (Math.min(tick, 30) - 12) * (1 - u));
}

function reactionSample({clips, poses}, {pose, plan, feet}, reaction) {
    const travel = pose.gripExit?.walk ?? pose.travel;
    const desk = pose.deskExit ?? pose.desk;
    const {kind, tick, side, shake} = reaction;
    let key = kind;
    let n = Math.floor(tick / 2);
    if (kind === 'Struggle' || kind === 'Limp')
        return suspended(clips, reaction, pose.gripExit?.elapsed);
    if (kind === 'Fold') {
        key = `Fold:${side}`;
    } else if (kind === 'LookBack') {
        // 到终点才停定时只回望，不再向前错步。给按住时的轻微抖动留出余量；
        // 途中停点距离终点至少有半步。刹步和重新迈步逐拍采样。
        const arrived = pose.gripExit?.arrived ?? Math.abs(feet.x - plan.targetX) < .08 * 240;
        key = `${arrived ? 'Arrived' : 'LookBack'}:${travel.direction}`;
        n = tick;
    } else if (kind === 'Bookmark') {
        key = `Bookmark:${desk.motion === 'Scan' ? 0 : desk.tick}:${side}`;
    } else if (kind === 'HandsOff') {
        key = `HandsOff:${desk.tick % 96}`;
    }
    const id = shake ? clips[`${key}:Shake`][Math.floor((shake - 1) / 2)] : clips[key][n];
    const {phase} = poses[id];
    if (phase === null || pose.gripExit?.elapsed)
        return [id, 0];
    const delta = phase - travel.phase;
    return [id, travel.direction * (delta - Math.round(delta)) * STRIDE];
}

// 在 Simulation.HitTest 的每个凸区域内取能容下整条色带的最大半宽。
// 两端留出像素滤波和事件取整的余量，不把步履间的空隙占作鼠标目标。
function halfWidth(top, bottom) {
    const y0 = (top - 1) / 240;
    const y1 = (bottom + 1) / 240;
    const oval = (cy, rx, ry) => {
        const dy = Math.max(Math.abs(y0 - cy), Math.abs(y1 - cy)) / ry;
        return rx * Math.sqrt(Math.max(0, 1 - dy * dy));
    };
    return 240 * Math.max(oval(-.76, .23, .24), oval(-.42, .2, .26),
        y0 >= -.26 && y1 <= 0 ? .14 : 0) - 1;
}

// 拎走时桌椅留在原地，使用自己的画布原点。既不跟随手中的身体变换，也不参与拾取。
function remains(atlas, exit) {
    const {feet} = exit;
    const left = Math.round(feet.x) - FOOT_X;
    const top = Math.round(feet.y) - FOOT_Y;
    const origin = {x: feet.x - left - 216 * PX, y: feet.y - top - GROUND * PX, scale: PX};
    const {chair, spell} = props(atlas, exit, null, origin);
    if (!chair)
        return null;
    return {left, top, chair, spell, desk: furniture(atlas, exit, null, origin)};
}

export class Renderer {
    constructor(directory) {
        this.atlas = new Atlas(directory);
        this.atlas.chair = groundLegs(this.atlas.chair, GROUND);
        this.atlas.desk = groundLegs(this.atlas.desk, GROUND);
    }

    _select(frame) {
        const {rest, unfold, travel, deskExit, gripExit, reaction} = frame.pose;
        const body = unfold.clip === 'None' ? rest : unfold;
        const exit = deskExit?.origin ? withdraw(deskExit) : null;
        const grip = gripExit && withdrawGrip(gripExit);
        const gesture = deskPose(this.atlas.clips, frame.pose, exit?.lead);
        // 先收手、离椅、站直。反应片已有随头转动的双眼，绝不能再盖普通眼片。
        const reacting = deskExit ? exit?.pose : unfold.clip === 'None' &&
            (grip ? grip.reaction : reaction.kind !== 'None' && reaction);
        const layer = reacting ? this.atlas.reactions : this.atlas;
        const [id, correction, angle = 0] = reacting ? reactionSample(layer, frame, reacting)
            : gesture === null ? sample(layer, body, grip?.travel ?? travel) : [gesture, 0];
        const index = reacting ? this.atlas.poses.length + id : id;
        const pose = layer.poses[id];
        const wave = body.clip === 'Wave';
        const local = this.atlas.reactions.clips;
        const portrait = reacting ? null : wave ? local.Wave[body.frame - 1]
            : headSample(local, id, frame.pose);
        const strip = portrait === null ? dragEyes(this.atlas, id, reacting, frame.pose) : null;
        const face = reacting || strip || portrait !== null && !wave ? '' : expression(frame.pose);
        // 读书与点头沿用当拍的指腹遮挡；只有撤手扶桌改用新手势的接触裁片。
        const patch = reacting && reacting.kind !== 'HandsOff' && gesture !== null
            ? this.atlas.poses[gesture].patch : pose.patch;
        return {body, grip, reacting, id, correction, angle, index, pose, face, portrait, patch, strip};
    }

    async prepareAsync(frame) {
        const selected = this._select(frame);
        if (this.atlas.blocks && !await this.atlas.ready(selected))
            return null;
        return this.prepare(frame, selected);
    }

    cancel() {
        this.atlas.blocks?.cancel();
        this.atlas.reactions.blocks?.cancel();
    }

    prepare(frame, selected = this._select(frame)) {
        const {propExit, gripExit, deskExit} = frame.pose;
        const {body, grip, reacting, id, correction, index, pose, face, portrait, patch} = selected;
        const left = Math.round(frame.feet.x) - FOOT_X;
        const top = Math.round(frame.feet.y) - FOOT_Y;
        const fx = frame.feet.x - left;
        const fy = frame.feet.y - top;
        const land = frame.activity === 'Landing' ? Math.sin(Math.PI * frame.progress) : 0;
        // 转身时逐渐收住呼吸缩放，不让坐面和裙摆相对滑动。
        const standing = body.clip === 'None' || body.clip === 'Wave';
        const free = standing ? 1 : body.clip === 'Align' ? 1 - body.frame / 12 : 0;
        const breath = free * .004 * Math.sin(frame.step * 2 * Math.PI / 218);
        const sy = PX * (1 + breath - .035 * land);
        // 肩心是拎起时的转轴。把裁片左上角也转到新位置，Clutter 和 Cairo
        // 就能在同一个局部原点缩放、旋转，拾取带和尾根也沿用这次变换。
        const [cx, cy] = pose.shoulders;
        let ax = fx + correction + (cx - 216) * PX;
        let ay = fy + (cy - GROUND) * sy;
        let angle = selected.angle;
        if (grip?.weight) {
            const [from] = reactionSample(this.atlas.reactions, frame, gripExit.origin);
            ax += grip.weight * (this.atlas.reactions.poses[from].shoulders[0] - cx) * PX;
        }
        if (deskExit?.lift.y) {
            // 原片靠脚蹬地起身，肩膀会先侧移再猛地抬高。离地后改由肩心领起，
            // 让脚和裙摆相对抓点自然垂下；转正时卸掉横向惯性，再接挣扎首姿。
            const {elapsed, lift} = deskExit;
            const {poses, clips} = this.atlas;
            const [a, b] = poses[clips.Sit.at(-1)].shoulders;
            const [u, v] = poses[clips.Front[0]].shoulders;
            const t = elapsed / 30;
            const ease = t * t * (3 - 2 * t);
            const follow = .8 * lift.y;
            ax += follow * (a + (u - a) * ease - cx) * PX;
            ay += follow * (b + (v - b) * ease - cy) * sy;
            angle = -7 * Math.PI / 180 * lift.x * Math.min(1, (30 - elapsed) / 8);
        }
        const c = Math.cos(angle), s = Math.sin(angle);
        const x = (u, v) => ax + c * (u - cx) * PX - s * (v - cy) * sy;
        const y = (u, v) => ay + s * (u - cx) * PX + c * (v - cy) * sy;
        const origin = {x: x(0, 0), y: y(0, 0), scale: PX};
        const {chair, spell} = props(this.atlas, frame.pose, pose.tip, origin, this._chair);
        const desk = furniture(this.atlas, frame.pose, patch, origin, this._desk);
        this._chair = chair;
        this._desk = desk;

        const boxes = [];
        // 以整行交替。挥手片从肩侧开始，上面的头部和下面的裙摆都属于原站姿。
        const local = portrait === null ? null : this.atlas.reactions.poses[portrait];
        const bands = local ? [...local.boxes, ...pose.boxes.filter(([, y]) =>
            y < local.crop[1] || y >= local.crop[1] + local.crop[3])] : pose.boxes;
        for (const [u, v, w, h] of bands) {
            // 身体中间的拾取带（原图 x=152–280）避开了右侧屏幕。
            // 桌沿和物品从 y=348 起，接触裁片从 304 起。保留头、上身和腰心。
            if (desk?.layer && v + h > (desk.patch ? 300 : 340))
                continue;
            // 不能用倾斜长条的包围盒，空白角会吞掉桌面点击。只转每个
            // 20×20 小块的中心，±7° 下角点误差 < 1.4，导出时已内缩 4 像素。
            const n = angle ? Math.ceil(w / 20) : 1;
            for (let i = 0; i < n; i++) {
                const mid = u + (i + .5) * w / n;
                const a = y(mid, v + h / 2) - h * sy / 2;
                const b = a + h * sy;
                const limit = Math.min(30, halfWidth(a - fy, b - fy));
                const center = x(mid, v + h / 2);
                const l = Math.max(fx - limit, center - w * PX / (2 * n));
                const r = Math.min(fx + limit, center + w * PX / (2 * n));
                if (r - l >= 2)
                    boxes.push([l, a, r - l, b - a]);
            }
        }

        const [u, v, width, height] = pose.crop;
        const [tx, ty] = pose.tail;
        // 起坐时骨盆向椅背移动，不能把这段侧向偏移再加给贴着桌边的心尖。
        // 尾根跟随贴图，末端保留模拟的横向余量和至少 13 像素的离地余量。
        const tail = frame.pose.tail;
        const rootShift = standing && !angle ? 0 : x(tx, ty) - fx;
        const rootY = y(tx, ty) - tail.root.y;
        const tailY = Math.min(rootY, fy - 13 - tail.heart.y);
        const bodyFrame = selected.strip ? this.atlas.dragFrame(selected)
            : reacting ? null : this.atlas.frame(id, face, portrait);
        const pixels = bodyFrame ? null : this.atlas.reaction(id);
        return {
            index, face, portrait, angle, left, top, boxes, chair, spell, desk,
            remains: propExit && remains(this.atlas, propExit),
            x: x(u, v), y: y(u, v), width, height, sx: PX, sy,
            surface: this.atlas.blocks ? bodyFrame : null, reuse: !!this.atlas.blocks,
            get pixels() { return bodyFrame ? bodyFrame.pixels : pixels; },
            tailX: x(tx, ty) - rootShift - tail.root.x, tailY, rootShift, rootDrop: rootY - tailY,
        };
    }
}

export function paintTail(cr, frame, image) {
    cr.save();
    cr.translate(image.tailX, image.tailY);
    drawTail(cr, frame, image.rootShift, image.rootDrop);
    cr.restore();
}

// 召椅魔法和尾巴在椅子与身体之间。桌具在身体前，引线盖在编织前沿。
export function paintBehind(cr, frame, image) {
    drawSpell(cr, image.spell);
    paintTail(cr, frame, image);
}

export function paintFront(cr, frame, image) {
    if (image.remains)
        drawSpell(cr, image.remains.spell);
    drawDesk(cr, (image.remains ?? image).desk);
}
