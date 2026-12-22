// gjs -m Desktop/tests/render.js local/output/reed-sprites [新预览目录]
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import {Renderer, WIDTH, HEIGHT, FOOT_X, FOOT_Y} from '../gnome/render.js';

const [sprites, previews] = ARGV;
const renderer = new Renderer(sprites);
if (previews)
    Gio.File.new_for_path(previews).make_directory(null);

// 独立对照 Simulation.HitTest；矩形每一行的左右边界都必须落在模拟身体内。
function hit(x, y) {
    x = (x - FOOT_X) / 240;
    y = (y - FOOT_Y) / 240;
    return (x / .23) ** 2 + ((y + .76) / .24) ** 2 <= 1 ||
        (x / .2) ** 2 + ((y + .42) / .26) ** 2 <= 1 ||
        (Math.abs(x) < .14 && y >= -.26 && y <= 0);
}

let count = 0;
let minAlpha = 255;
function verify(frame, name) {
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH, HEIGHT);
    const cr = new Cairo.Context(surface);
    renderer.draw(cr, frame);
    cr.$dispose();
    if (previews && name)
        surface.writeToPNG(`${previews}/${name}.png`);
    const rgba = Gdk.pixbuf_get_from_surface(surface, 0, 0, WIDTH, HEIGHT).get_pixels();
    const alpha = (x, y) => rgba[(y * WIDTH + x) * 4 + 3];
    const boxes = renderer.pickBoxes(frame);
    const heartX = Math.round(FOOT_X + frame.pose.tail.heart.x - frame.feet.x);
    const heartY = Math.round(FOOT_Y + frame.pose.tail.heart.y - frame.feet.y);
    if (alpha(0, 0) !== 0 || alpha(heartX, heartY) < 240 ||
        !boxes.some(([x, y, w, h]) => x < FOOT_X && x + w > FOOT_X && y <= 141 && y + h > 141))
        throw new Error('透明背景、尾尖位置或身体中心命中有误');
    for (const [x, y, w, h] of boxes) {
        for (let row = Math.floor(y); row < y + h; row++) {
            if (!hit(x, row) || !hit(x + w, row) || !hit(x, row + 1) || !hit(x + w, row + 1))
                throw new Error(`模拟未命中 ${frame.activity} ${frame.progress} @ ${x},${row}`);
            for (let col = Math.floor(x); col < x + w; col++) {
                minAlpha = Math.min(minAlpha, alpha(col, row));
                if (minAlpha < 224)
                    throw new Error(`透明处命中 ${frame.activity} ${frame.progress} @ ${col},${row}: ${minAlpha}`);
            }
        }
    }
    count++;
    return rgba;
}

// 固定头部，测同一只眼虹膜红色的重心与强度；翻身不能把屏幕左右颠倒。
function eye(frame, x, blink) {
    frame.pose = {...frame.pose, eyes: {x}, blink};
    const rgba = verify(frame, `eye-${frame.facing}-${x}-${blink}`);
    let weight = 0;
    let total = 0;
    for (let row = 49; row < 61; row++) {
        for (let col = 192; col < 205; col++) {
            const i = (row * WIDTH + col) * 4;
            const red = Math.max(0, rgba[i] - rgba[i + 1] - 40);
            weight += red;
            total += red * col;
        }
    }
    return {center: total / weight, weight};
}

// 负原点、两种朝向与最远视线，覆盖跨步、变高、落地的整个周期。
for (const facing of [-1, 1]) {
    const feet = {x: -340.5, y: 900};
    const at = (dx, dy) => ({x: feet.x + dx * facing, y: feet.y + dy});
    const tail = {root: at(-29, -91), bend: at(-77, -41), curl: at(-161, -58), heart: at(-134, -101)};
    const still = {feet, facing, activity: 'Idle', progress: 0, step: 0, pose: {tail, head: {x: 0, y: 0}}};
    const [left, open, right] = [-1, 0, 1].map(x => eye(still, x, 0));
    if (!(left.center < open.center && open.center < right.center && eye(still, 0, 1).weight < open.weight / 2))
        throw new Error('眼神方向或眨眼有误');
    for (const activity of ['Idle', 'Walking', 'Landing', 'SittingDown', 'Seated', 'StandingUp']) {
        for (let i = 0; i <= 16; i++) {
            const progress = i / 16;
            const head = {x: i ? facing : 0, y: i % 2 ? -1 : 1};
            const pose = {head, eyes: head, blink: i === 16 ? 1 : 0, tail, attentive: true};
            const frame = {feet, facing, activity, progress, pose, step: i * 13, velocity: {x: 288 * facing}};
            const preview = [0, 4, 8, 12, 16].includes(i) && `${activity}-${facing}-${i}`;
            verify(frame, preview);
        }
    }
}
print(`${count} frames, all picks inside body, minimum opacity ${minAlpha}/255`);
