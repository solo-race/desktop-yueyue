// 用两边各自的选片、特效和尾巴，在同一透明画布上对照最终合成，不写逐帧图片。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import System from 'system';
import {WIDTH, HEIGHT, paintPet} from './studio.js';

const [original, current, trace] = ARGV;
const {obstructed} = await import(Gio.File.new_for_path(current).get_child('pipe.js').get_uri());
async function take(root) {
    const effects = await import(Gio.File.new_for_path(root).get_child('render.js').get_uri());
    if (effects.WIDTH !== WIDTH || effects.HEIGHT !== HEIGHT)
        throw new Error('画布尺寸不符');
    return {renderer: new effects.Renderer(`${root}/sprites`), effects};
}

function draw(frame, image, effects, scale) {
    const w = WIDTH * scale, h = HEIGHT * scale;
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, w, h);
    const cr = new Cairo.Context(surface);
    cr.scale(scale, scale);
    paintPet(cr, frame, image, effects);
    cr.$dispose();
    const bytes = Gdk.pixbuf_get_from_surface(surface, 0, 0, w, h).read_pixel_bytes();
    surface.finish();
    return bytes;
}

// 模拟只给出骨架和占位。用实际画出来的最外侧像素逐行探测，避免转身时的
// 心尖、被拎起时的鞋尖越过旧帧保护范围。落脚线以下的抗锯齿已裁出工作区。
function checkEdges(frame, image, pixels) {
    const floor = frame.grounded ? frame.feet.y : Infinity;
    for (let row = 0; row < HEIGHT && image.top + row < floor; row++) {
        const alpha = x => pixels[4 * (row * WIDTH + x) + 3];
        let left = 0, right = WIDTH - 1;
        while (left < WIDTH && alpha(left) <= 16)
            left++;
        if (left === WIDTH)
            continue;
        while (alpha(right) <= 16)
            right--;
        for (const col of [left, right]) {
            const pixel = {x: image.left + col, y: image.top + row, width: 1, height: 1};
            if (!obstructed(frame, [pixel]))
                throw new Error(`避让遗漏画面边缘：${frame.activity} / ${frame.step} @ ${pixel.x},${pixel.y}`);
        }
    }
}

const before = await take(original), after = await take(current);
const stream = new Gio.DataInputStream({base_stream: Gio.File.new_for_path(trace).read(null)});
let count = 0;
for (;;) {
    const [line] = stream.read_line_utf8(null);
    if (line === null)
        break;
    const frame = JSON.parse(line.slice(line.indexOf(' ') + 1));
    const a = before.renderer.prepare(frame);
    const b = await after.renderer.prepareAsync(frame);
    if (a.left !== b.left || a.top !== b.top)
        throw new Error(`桌面原点不符：${count}`);
    for (const scale of [1, 2]) {
        const painted = draw(frame, b, after.effects, scale);
        if (!draw(frame, a, before.effects, scale).equal(painted))
            throw new Error(`合成不符：${count} / ${frame.activity} / ${scale}×`);
        if (scale === 1)
            checkEdges(frame, b, painted.get_data());
    }
    if (++count % 30 === 0)
        System.gc(); // 只在离屏审片时限制 Gdk 临时画布的存活期。
}
stream.close(null);
after.renderer.cancel();
if (!count)
    throw new Error('缺少对照帧');
print(`${count} composites identical at both 240 and 480 px`);
