// gjs -m Desktop/tests/render.js local/output/reed-lune [新预览目录]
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
function verify(frame, name, scale = 1) {
    const width = WIDTH * scale;
    const height = HEIGHT * scale;
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, width, height);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    renderer.draw(cr, frame);
    cr.$dispose();
    if (previews && name)
        surface.writeToPNG(`${previews}/${name}.png`);
    const rgba = Gdk.pixbuf_get_from_surface(surface, 0, 0, width, height).get_pixels();
    const alpha = (x, y) => rgba[(y * width + x) * 4 + 3];
    const boxes = renderer.pickBoxes(frame);
    const heartX = Math.round((FOOT_X + frame.pose.tail.heart.x - frame.feet.x) * scale);
    const heartY = Math.round((FOOT_Y + frame.pose.tail.heart.y - frame.feet.y) * scale);
    const {heart, p15} = frame.pose.tail;
    const tangent = Math.atan2(heart.y - p15.y, heart.x - p15.x);
    const tipX = Math.round(heartX + Math.cos(tangent) * 6 * scale);
    const tipY = Math.round(heartY + Math.sin(tangent) * 6 * scale);
    const tip = (tipY * width + tipX) * 4;
    if (alpha(tipX, tipY) < 240 || rgba[tip] + rgba[tip + 1] + rgba[tip + 2] > 6)
        throw new Error('尾尖应沿末节延伸成实心黑色心形');
    if (alpha(0, 0) !== 0 || alpha(heartX, heartY) < 240 ||
        !boxes.some(([x, y, w, h]) => x < FOOT_X && x + w > FOOT_X && y <= 141 && y + h > 141))
        throw new Error('透明背景、尾尖位置或身体中心命中有误');
    for (const [x, y, w, h] of boxes) {
        for (let row = Math.floor(y * scale); row < (y + h) * scale; row++) {
            const top = row / scale;
            const bottom = (row + 1) / scale;
            if (!hit(x, top) || !hit(x + w, top) || !hit(x, bottom) || !hit(x + w, bottom))
                throw new Error(`模拟未命中 ${frame.activity} ${frame.progress} @ ${x},${row}`);
            for (let col = Math.floor(x * scale); col < (x + w) * scale; col++) {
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
    const rgba = verify(frame, `eye-${frame.activity}-${frame.facing}-${x}-${blink}`);
    const y = frame.activity === 'Seated' ? 143 : 55;
    let weight = 0;
    let total = 0;
    for (let row = y - 6; row < y + 6; row++) {
        for (let col = 192; col < 205; col++) {
            const i = (row * WIDTH + col) * 4;
            const red = Math.max(0, rgba[i] - rgba[i + 1] - 40);
            weight += red;
            total += red * col;
        }
    }
    return {center: total / weight, weight};
}

// 同一批真实回帧在两种设备密度下仍用逻辑坐标命中。同步回放只用于离屏测试。
const dll = Gio.File.new_for_uri(import.meta.url).get_parent()
    .resolve_relative_path('../bin/Release/net10.0/Desktop.dll');
const area = {x: -1280, y: 0, width: 1280, height: 720};
const drag = [[0], [40_000, 'Down', -640, 600], [200_000, 'Move', -560, 380],
    [150_000, 'Up', -560, 380], [250_000], [250_000], [250_000]];
const lines = drag.map(([elapsedUs, kind, x, y]) => JSON.stringify({
    elapsedUs, area, inputs: kind ? [{offsetUs: elapsedUs, kind, x, y}] : [],
}));
// 快进到第一次休息前，再以桌面帧率回放完整的屈膝、停留和起身。
for (const [n, elapsedUs] of [[100, 250_000], [200, 33_333]])
    lines.push(...Array(n).fill(JSON.stringify({elapsedUs, area, inputs: []})));
const child = Gio.Subprocess.new(['/usr/bin/dotnet', dll.get_path()],
    Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
const [, output] = child.communicate_utf8(lines.join('\n') + '\n', null);
if (!child.get_successful())
    throw new Error('模拟回放失败，请先构建 Desktop Release');
const replay = output.trimEnd().split('\n').map(line => JSON.parse(line));
const frames = replay.slice(0, drag.length);
if (frames.map(f => f.activity).join() !== 'Idle,Held,Held,Falling,Falling,Landing,Idle')
    throw new Error('拎起、放下、着地和恢复动作不符');
for (const [index, frame] of frames.entries()) {
    verify(frame);
    verify(frame, `drag-${index}-${frame.activity}@2x`, 2);
}

// 站立时两只鞋分居中线两侧，坐下后屈膝并向右侧收脚。每一行都必须连到鞋底。
const down = new Set();
const up = new Set();
for (const frame of replay.slice(-200)) {
    const {activity, progress} = frame;
    if (!['SittingDown', 'Seated', 'StandingUp'].includes(activity))
        continue;
    const index = activity === 'Seated' ? 8 :
        Math.round(8 * (activity === 'SittingDown' ? progress : 1 - progress));
    const seen = activity === 'StandingUp' ? up : down;
    const name = !seen.has(index) && `${activity}-${index}`;
    seen.add(index);
    const pixels = verify(frame, name);
    if (name)
        verify(frame, `${name}@2x`, 2);
    for (let y = 155; y <= FOOT_Y - 3; y++) {
        let width = 0;
        for (let x = FOOT_X - 48; x <= FOOT_X + 48; x++) {
            const offset = (y * WIDTH + x) * 4;
            if (pixels[offset + 3] > 200 && (y < FOOT_Y - 3 || pixels[offset] < 110))
                width++;
        }
        if (width < 8)
            throw new Error(`裙摆、双腿或鞋底断开：${activity} ${index} @ ${y}`);
    }
    const alphaAtSole = dx => pixels[((FOOT_Y - 4) * WIDTH + FOOT_X + dx) * 4 + 3];
    if ((index === 0 && (alphaAtSole(-11) < 225 || alphaAtSole(11) < 225)) ||
        (index === 8 && (alphaAtSole(-11) > 10 || alphaAtSole(34) < 225)))
        throw new Error('站姿或坐姿的鞋底未落在预期位置');
}
if (down.size !== 9 || up.size !== 9)
    throw new Error('未完整走过坐下与起身的九个姿态');

// 负原点、两种朝向与最远视线，覆盖跨步、变高、落地的整个周期。
for (const facing of [-1, 1]) {
    const {feet, pose} = frames[0];
    const tail = {};
    for (const [key, point] of Object.entries(pose.tail))
        tail[key] = {x: feet.x + (point.x - feet.x) * facing, y: point.y};
    const still = {feet, facing, activity: 'Idle', progress: 0, step: 0, pose: {tail, head: {x: 0, y: 0}}};
    const seated = replay.find(f => f.activity === 'Seated');
    for (const sample of [still, {...seated, facing}]) {
        const [left, open, right] = [-1, 0, 1].map(x => eye(sample, x, 0));
        if (!(left.center < open.center && open.center < right.center && eye(sample, 0, 1).weight < open.weight / 2))
            throw new Error(`${sample.activity} 眼神方向或眨眼有误`);
    }
    for (const activity of ['Idle', 'Walking', 'Landing', 'SittingDown', 'Seated', 'StandingUp']) {
        for (let i = 0; i <= 16; i++) {
            const progress = i / 16;
            const head = {x: i ? facing : 0, y: i % 2 ? -1 : 1};
            const pose = {head, eyes: head, blink: i === 16 ? 1 : 0, tail, attentive: true};
            const frame = {feet, facing, activity, progress, pose, step: i * 13, velocity: {x: 288 * facing}};
            const preview = ['Idle', 'Walking', 'Landing'].includes(activity) &&
                [0, 4, 8, 12, 16].includes(i) && `${activity}-${facing}-${i}`;
            verify(frame, preview);
        }
    }
}

print(`${count} frames, all picks inside body, minimum opacity ${minAlpha}/255`);
