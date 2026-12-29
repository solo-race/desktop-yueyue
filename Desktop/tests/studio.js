// 仅在离屏检查和预览中使用 Gdk 4；桌面扩展用原生纹理显示相同的 RGBA。
import Gdk from 'gi://Gdk?version=4.0';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';

// 回放使用本机打包目录中的绘制代码和模拟进程；遗漏扩展依赖时不能靠源码补齐。
const render = await import(Gio.File.new_for_path(ARGV[0]).get_child('render.js').get_uri());
export const {Renderer, WIDTH, HEIGHT, paintTail, paintBehind, paintFront} = render;

export const rgbaBytes = pixels => pixels instanceof Uint8Array ? pixels : pixels.get_data();

export function replay(root, area, ticks, workHint, skip = 0) {
    const lines = ticks.map(([elapsedUs, kind, x, y, scene]) => JSON.stringify({
        elapsedUs, area, workHint, scene, inputs: kind ? [{offsetUs: elapsedUs, kind, x, y}] : [],
    }));
    const child = Gio.Subprocess.new(['/usr/bin/dotnet', `${root}/bin/Desktop.dll`],
        Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
    const [, output] = child.communicate_utf8(lines.join('\n') + '\n', null);
    const frames = output.trimEnd().split('\n');
    if (!child.get_successful() || frames.length !== lines.length)
        throw new Error('桌面模拟回放失败');
    return frames.slice(skip).map(line => JSON.parse(line));
}

// 两条真实自主行程。以开始读写为第 0 拍，镜头外的时间也必须经模拟推进。
// 每次请求至多 250 ms；只在召唤、使用、休息和恢复附近逐拍取景。
export const deskArea = {x: -1280.25, y: -53.25, width: 1280, height: 720};

export function intervals(step, end, stride) {
    const ticks = [];
    const us = n => Math.ceil(n * 1_000_000 / 60);
    while (step < end) {
        const next = Math.min(step + stride, end);
        ticks.push([us(next) - us(step)]);
        step = next;
    }
    return ticks;
}

export function deskJourney(root, work) {
    const start = work ? 5873 : 5980;
    const windows = [[-540, 540], [1680, 2040], [107760, 109920]];
    // 工作第一次走动后继续，第二次才改做别的；同一进程再走完一段。
    if (work)
        windows.push([217320, 219020]);
    const ticks = [];
    let step = 0;
    for (const [a, b] of windows) {
        ticks.push(...intervals(step, start + a - 1, 15), ...intervals(start + a - 1, start + b, 1));
        step = start + b;
    }
    const frames = new Map();
    for (const frame of replay(root, deskArea, ticks, work))
        frames.set(frame.step - start, frame);
    const at = t => {
        const frame = frames.get(t);
        if (!frame)
            throw new Error(`桌前行程未逐拍采样：${t}`);
        return frame;
    };
    if (at(-297).activity !== 'SittingDown' || at(-72).activity !== 'Furnishing' ||
        at(0).activity !== (work ? 'Working' : 'Reading') || at(0).pose.rest.tick !== 0 ||
        at(107939).pose.desk.motion !== (work ? 'Review' : 'CloseBook') ||
        at(107940).pose.desk.motion !== 'Release' || at(107999).pose.rest.tick !== 107999 ||
        at(108000).activity !== 'Clearing' || at(108030).activity !== 'StandingUp' ||
        at(108255).activity !== 'Stretching' || at(108465).plan.reason !== 'MovementBreak')
        throw new Error('自主行程或半小时边界与桌前片段不符');
    return at;
}

// 从同一种子无干预推进到该拍，再输入按下、移动、放下等操作。
export function deskInput(root, work, frame, events) {
    const ticks = intervals(0, frame.step, 15);
    return replay(root, deskArea, [...ticks, ...events], work).slice(ticks.length);
}

export function paintBody(cr, {pixels, x, y, width, height, sx, sy, angle = 0, opacity = 1}) {
    const pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(pixels, GdkPixbuf.Colorspace.RGB,
        true, 8, width, height, width * 4);
    cr.save();
    cr.translate(x, y);
    cr.rotate(angle);
    cr.scale(sx, sy);
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0);
    cr.paintWithAlpha(Math.round(opacity * 255) / 255);
    cr.restore();
}

export function paintPet(cr, frame, image, effects = render) {
    if (image.remains) {
        const {chair, desk, left, top} = image.remains;
        cr.save();
        cr.translate(left - image.left, top - image.top);
        paintBody(cr, chair);
        if (desk)
            paintBody(cr, desk.layer);
        effects.paintFront(cr, frame, image);
        cr.restore();
    }
    if (image.chair)
        paintBody(cr, image.chair);
    effects.paintBehind(cr, frame, image);
    paintBody(cr, image);
    if (image.desk?.layer)
        paintBody(cr, image.desk.layer);
    if (!image.remains)
        effects.paintFront(cr, frame, image);
}
