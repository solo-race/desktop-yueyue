import Cairo from 'cairo';
import {drawTail} from './tail.js';

// 逻辑坐标；两侧为模拟的尾巴及快速拖动时的滞后留白。
export const WIDTH = 416;
export const HEIGHT = 272;
export const FOOT_X = 208;
export const FOOT_Y = 256;

// Reed × Lune 鞋底在 (216, 537)。只有站立时，裙摆下方才是两条分开的腿。
const PX = 240 / 510;
const CUT = 430;
const TAU = 2 * Math.PI;
const FACES = ['open', 'blink', 'left', 'right'];
const TOP = [27, 53, 78, 101, 124, 146, 167, 188, 207];

// 原图中实测不透明的中心带：[上沿，下沿，半宽]。缩窄到模拟的身体命中区内。
const BODY = [[54, 70, 27], [70, 91, 35], [91, 166, 44], [166, 223, 52],
    [223, 268, 34], [268, 410, 60]];
const LEG = [[438, 466, 5], [466, 500, 3], [500, 528, 3]];
// 坐下时用各帧头顶的相对行号，不把站立时的腿部命中区留在空白处。
const SITTING = [[20, 39, 30], [39, 72, 38], [72, 125, 45], [125, 177, 51],
    [177, 222, 34], [222, 240, 44], [240, 293, 55]];

function posture({activity, progress}) {
    if (activity === 'Seated')
        return 8;
    if (activity === 'SittingDown' || activity === 'StandingUp')
        return Math.round(8 * (activity === 'SittingDown' ? progress : 1 - progress));
    return 0;
}

function standingParts({activity, progress, step, velocity, pose}) {
    const phase = activity === 'Walking' ? TAU * progress : 0;
    const stride = Math.sin(phase);
    const land = activity === 'Landing' ? Math.sin(Math.PI * progress) : 0;
    const knee = Math.round(FOOT_Y - (537 - CUT) * PX + 6 * land - 2 * stride ** 2);
    const breath = Math.sin(step * TAU / 218);
    const tilt = .026 * pose.head.x + .01 * stride;
    const stretch = 1 + .006 * breath - .012 * pose.head.y - .022 * land;
    const result = [{side: 0, cx: 216, x: FOOT_X, y: knee, angle: tilt, sy: PX * stretch, rows: BODY}];

    // 支撑脚留在地面，另一只脚沿步态周期抬起。
    for (const side of [-1, 1]) {
        const lift = 6 * Math.max(0, side * stride) ** 2;
        const angle = activity === 'Walking' ? side * .09 * Math.cos(phase) * velocity.x / 288 : 0;
        result.push({
            side, cx: 216 + side * 22, x: FOOT_X + side * 22 * PX, y: knee, angle,
            sy: (FOOT_Y - knee - lift) / (537 - CUT), rows: LEG,
        });
    }
    return result;
}

export class Renderer {
    constructor(directory) {
        this._sprites = {};
        const transitions = Array.from({length: 7}, (_, i) => `sit-${i + 1}`);
        for (const name of [...FACES, ...FACES.map(face => `sit-${face}`), ...transitions]) {
            const surface = Cairo.ImageSurface.createFromPNG(`${directory}/${name}.png`);
            if (surface.getWidth() !== 432 || surface.getHeight() !== 576 ||
                surface.getFormat() !== Cairo.Format.ARGB32)
                throw new Error(`Reed 须为 432×576 透明图：${name}.png`);
            this._sprites[name] = surface;
        }
    }

    draw(cr, frame) {
        cr.save();
        cr.translate(FOOT_X - frame.feet.x, FOOT_Y - frame.feet.y);
        drawTail(cr, frame);
        cr.restore();
        const {blink, eyes, attentive} = frame.pose;
        const threshold = attentive ? .04 : .14;
        const image = blink >= .5 ? 'blink' : eyes.x < -threshold ? 'left' :
            eyes.x > threshold ? 'right' : 'open';
        const index = posture(frame);
        if (index) {
            // 连同鞋袜、屈膝与铺开的裙摆整张播放。起身使用相同的七张中间帧。
            cr.save();
            cr.translate(FOOT_X, FOOT_Y);
            cr.scale(PX, PX);
            cr.setSourceSurface(this._sprites[`sit-${index === 8 ? image : index}`], -216, -537);
            cr.paint();
            cr.restore();
            return;
        }
        for (const {side, cx, x, y, angle, sy} of standingParts(frame)) {
            cr.save();
            if (side === 0)
                cr.rectangle(0, 0, WIDTH, y);
            else
                cr.rectangle(side < 0 ? 0 : FOOT_X, y, FOOT_X, HEIGHT - y);
            cr.clip();
            cr.translate(x, y);
            cr.rotate(angle);
            cr.scale(PX, sy);
            cr.setSourceSurface(this._sprites[image], -cx, -CUT);
            cr.paint();
            cr.restore();
        }
    }

    pickBoxes(frame) {
        const index = posture(frame);
        if (index) {
            const y = FOOT_Y - (537 - TOP[index]) * PX;
            return SITTING.map(([top, bottom, radius]) => [
                FOOT_X - radius * PX, y + top * PX, 2 * radius * PX, (bottom - top) * PX,
            ]);
        }
        const boxes = [];
        for (const {x, y, angle, sy, rows} of standingParts(frame)) {
            for (const [top, bottom, radius] of rows) {
                const dy = ((top + bottom) / 2 - CUT) * sy;
                const left = x - dy * Math.sin(angle) - radius * PX;
                boxes.push([left, y + (top - CUT) * sy, 2 * radius * PX, (bottom - top) * sy]);
            }
        }
        return boxes;
    }
}
