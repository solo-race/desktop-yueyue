import {Atlas, CYCLE} from './atlas.js';
import {drawTail} from './tail.js';
import {props, drawSpell} from './spell.js';
import {deskPose, furniture, drawDesk} from './desk.js';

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

function expression({blink, eyes, attentive}) {
    if (blink >= .8)
        return 'blink';
    if (blink >= .3)
        return 'half';
    const threshold = attentive ? .04 : .14;
    return eyes.x < -threshold ? 'left' : eyes.x > threshold ? 'right' : '';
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

export class Renderer {
    constructor(directory) {
        this.atlas = new Atlas(directory);
    }

    prepare(frame) {
        const {rest, unfold, travel} = frame.pose;
        const body = unfold.clip === 'None' ? rest : unfold;
        const gesture = deskPose(this.atlas.clips, frame.pose);
        const [index, correction] = gesture === null
            ? sample(this.atlas, body, travel) : [gesture, 0];
        const pose = this.atlas.poses[index];
        const face = expression(frame.pose);
        const left = Math.round(frame.feet.x) - FOOT_X;
        const top = Math.round(frame.feet.y) - FOOT_Y;
        const fx = frame.feet.x - left;
        const fy = frame.feet.y - top;
        const land = frame.activity === 'Landing' ? Math.sin(Math.PI * frame.progress) : 0;
        // 转身时逐渐收住呼吸缩放，不让坐面和裙摆相对滑动。
        const free = body.clip === 'None' ? 1 : body.clip === 'Align' ? 1 - body.frame / 12 : 0;
        const breath = free * .004 * Math.sin(frame.step * 2 * Math.PI / 218);
        const sy = PX * (1 + breath - .035 * land);
        const x = u => fx + correction + (u - 216) * PX;
        const y = v => fy + (v - GROUND) * sy;
        const origin = {x: x(0), y: y(0), scale: PX};
        const {chair, spell} = props(this.atlas, rest, pose.tip, origin, this._chair);
        const desk = furniture(this.atlas, frame.pose, pose.patch, origin, this._desk);
        this._chair = chair;
        this._desk = desk;

        const boxes = [];
        for (const [u, v, w, h] of pose.boxes) {
            // 身体中间的拾取带（原图 x=152–280）避开了右侧屏幕。
            // 桌沿和物品从 y=348 起，接触裁片从 304 起。保留头、上身和腰心。
            if (desk?.layer && v + h > (desk.patch ? 300 : 340))
                continue;
            const a = y(v);
            const b = y(v + h);
            const limit = Math.min(30, halfWidth(a - fy, b - fy));
            const l = Math.max(fx - limit, x(u));
            const r = Math.min(fx + limit, x(u + w));
            if (r - l >= 2)
                boxes.push([l, a, r - l, b - a]);
        }

        const [u, v, width, height] = pose.crop;
        const [tx, ty] = pose.tail;
        // 起坐时骨盆向椅背移动，不能把这段侧向偏移再加给贴着桌边的心尖。
        // 尾根跟随贴图，末端保留模拟的横向余量和至少 13 像素的离地余量。
        const tail = frame.pose.tail;
        const rootShift = body.clip === 'None' ? 0 : x(tx) - fx;
        const rootY = y(ty) - tail.root.y;
        const tailY = Math.min(rootY, fy - 13 - tail.heart.y);
        return {
            index, face, left, top, boxes, chair, spell, desk,
            x: x(u), y: y(v), width, height, sx: PX, sy,
            pixels: this.atlas.image(index, face),
            tailX: x(tx) - rootShift - tail.root.x, tailY, rootShift, rootDrop: rootY - tailY,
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
    drawDesk(cr, image.desk);
}
