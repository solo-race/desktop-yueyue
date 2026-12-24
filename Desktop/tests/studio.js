// 仅在离屏检查和预览中使用 Gdk 4；桌面扩展用原生纹理显示相同的 RGBA。
import Gdk from 'gi://Gdk?version=4.0';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';

// 回放使用本机打包目录中的绘制代码和模拟进程；遗漏扩展依赖时不能靠源码补齐。
export const {Renderer, WIDTH, HEIGHT, paintTail, paintBehind} =
    await import(Gio.File.new_for_path(ARGV[0]).get_child('render.js').get_uri());

export function replay(root, area, ticks, workHint) {
    const lines = ticks.map(([elapsedUs, kind, x, y]) => JSON.stringify({
        elapsedUs, area, workHint, inputs: kind ? [{offsetUs: elapsedUs, kind, x, y}] : [],
    }));
    const child = Gio.Subprocess.new(['/usr/bin/dotnet', `${root}/bin/Desktop.dll`],
        Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
    const [, output] = child.communicate_utf8(lines.join('\n') + '\n', null);
    const frames = output.trimEnd().split('\n');
    if (!child.get_successful() || frames.length !== lines.length)
        throw new Error('桌面模拟回放失败');
    return frames.map(line => JSON.parse(line));
}

export function paintBody(cr, {pixels, x, y, width, height, sx, sy, opacity = 1}) {
    const pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(pixels, GdkPixbuf.Colorspace.RGB,
        true, 8, width, height, width * 4);
    cr.save();
    cr.translate(x, y);
    cr.scale(sx, sy);
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0);
    cr.paintWithAlpha(Math.round(opacity * 255) / 255);
    cr.restore();
}

export function paintPet(cr, frame, image) {
    if (image.chair)
        paintBody(cr, image.chair);
    paintBehind(cr, frame, image);
    paintBody(cr, image);
}
