import Cairo from 'cairo';

// 逻辑坐标；两侧为模拟的尾巴及快速拖动时的滞后留白。
export const WIDTH = 416;
export const HEIGHT = 272;
export const FOOT_X = 208;
export const FOOT_Y = 256;

// Reed 的脚底在 (216, 537)。裙摆以下只剩两条分开的腿，沿同一像素行裁切。
const PX = 240 / 503;
const CUT = 434;
const TAU = 2 * Math.PI;

// 原图中实测不透明的中心带：[上沿，下沿，半宽]。缩窄到模拟的身体命中区内。
const BODY = [[54, 70, 27], [70, 91, 35], [91, 166, 44], [166, 223, 52],
    [223, 268, 34], [268, 417, 60]];
const LEG = [[438, 466, 5], [466, 500, 3], [500, 528, 3]];

function parts({activity, progress, step, velocity, pose}) {
    const sit = activity === 'Seated' ? 1 : activity === 'SittingDown' ? progress :
        activity === 'StandingUp' ? 1 - progress : 0;
    const phase = activity === 'Walking' ? TAU * progress : 0;
    const stride = Math.sin(phase);
    const land = activity === 'Landing' ? Math.sin(Math.PI * progress) : 0;
    const knee = Math.round(FOOT_Y - (537 - CUT) * PX + 33.6 * sit +
        6 * land - 2 * stride ** 2);
    const breath = Math.sin(step * TAU / 218);
    const tilt = .026 * pose.head.x + .01 * stride;
    const stretch = 1 + .006 * breath - .012 * pose.head.y - .022 * land;
    const result = [{side: 0, cx: 216, x: FOOT_X, y: knee, angle: tilt, sy: PX * stretch, rows: BODY}];

    // 支撑脚留在地面，另一只脚沿步态周期抬起。坐下时只收腿，不压扁脸和衣裙。
    for (const side of [-1, 1]) {
        const lift = 6 * Math.max(0, side * stride) ** 2;
        const angle = activity === 'Walking' ? side * .09 * Math.cos(phase) * velocity.x / 288 : 0;
        result.push({
            side, cx: 216 + side * 21.5, x: FOOT_X + side * 21.5 * PX, y: knee, angle,
            sy: (FOOT_Y - knee - lift) / (537 - CUT), rows: LEG,
        });
    }
    return result;
}

function drawTail(cr, {feet, facing, pose: {tail: {root, bend, curl, heart}}}) {
    cr.save();
    cr.translate(FOOT_X - feet.x, FOOT_Y - feet.y);
    cr.moveTo(root.x, root.y);
    cr.curveTo(bend.x, bend.y, curl.x, curl.y, heart.x, heart.y);
    cr.setSourceRGBA(.97, .88, .94, .55);
    cr.setLineWidth(5);
    cr.strokePreserve();
    cr.setSourceRGB(.14, .09, .17);
    cr.setLineWidth(3.6);
    cr.strokePreserve();
    cr.setSourceRGB(.37, .27, .36);
    cr.setLineWidth(1.2);
    cr.stroke();

    cr.translate(heart.x, heart.y);
    cr.rotate(.32 * facing);
    cr.moveTo(0, 9);
    cr.curveTo(-18, -3, -6, -14, 0, -6);
    cr.curveTo(6, -14, 18, -3, 0, 9);
    cr.closePath();
    const ruby = new Cairo.LinearGradient(0, -9, 0, 9);
    ruby.addColorStopRGB(0, .93, .29, .43);
    ruby.addColorStopRGB(1, .35, .04, .18);
    cr.setSource(ruby);
    cr.fillPreserve();
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setSourceRGB(.15, .08, .16);
    cr.setLineWidth(1.8);
    cr.stroke();
    cr.setSourceRGBA(1, .91, .92, .9);
    cr.arc(-4.5, -4.6, 1.4, 0, TAU);
    cr.fill();
    cr.restore();
}

export class Renderer {
    constructor(directory) {
        this._sprites = {};
        for (const name of ['open', 'blink', 'left', 'right']) {
            const surface = Cairo.ImageSurface.createFromPNG(`${directory}/${name}.png`);
            if (surface.getWidth() !== 432 || surface.getHeight() !== 576 ||
                surface.getFormat() !== Cairo.Format.ARGB32)
                throw new Error(`Reed 须为 432×576 透明图：${name}.png`);
            this._sprites[name] = surface;
        }
    }

    draw(cr, frame) {
        drawTail(cr, frame);
        const {blink, eyes, attentive} = frame.pose;
        const threshold = attentive ? .04 : .14;
        const image = blink >= .5 ? 'blink' : eyes.x < -threshold ? 'left' :
            eyes.x > threshold ? 'right' : 'open';
        for (const {side, cx, x, y, angle, sy} of parts(frame)) {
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
        const boxes = [];
        for (const {x, y, angle, sy, rows} of parts(frame)) {
            for (const [top, bottom, radius] of rows) {
                const dy = ((top + bottom) / 2 - CUT) * sy;
                const left = x - dy * Math.sin(angle) - radius * PX;
                boxes.push([left, y + (top - CUT) * sy, 2 * radius * PX, (bottom - top) * sy]);
            }
        }
        return boxes;
    }
}
