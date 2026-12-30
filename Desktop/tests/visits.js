// 共用审片和回归行程。只构造桌面请求，绝不指定姿态、随机结果、显隐或目的地。
import Gio from 'gi://Gio';
import {intervals, replay} from './studio.js';

const {obstructed} = await import(Gio.File.new_for_path(ARGV[0]).get_child('pipe.js').get_uri());
const box = (x, y, width, height) => ({x, y, width, height});
const area = box(0, 0, 1280, 720);
const editor = box(490, 86, 710, 576);
const dialog = box(1040, 330, 220, 290);
const at = (x, y) => ({x, y});
const hello = t => at(1090, t < 60 ? 90 : 160);
const scenes = {
    // 先快速横穿，稍后从右侧缓缓靠近，在角尖外停住。另两段对照正上方和左侧。
    approach: {start: 1, count: 300, cursor: t => {
        if (t < 16)
            return at(42, 401);
        if (t < 34)
            return at(42 + 66 * (t - 16), 401);
        const u = Math.min(1, Math.max(0, (t - 66) / 58));
        return at(1230 - u * 408, 401 + u * 68);
    }},
    left: {start: 120, count: 172, cursor: () => at(422, 446)},
    above: {start: 120, count: 172, cursor: () => at(640, 322)},
    taps: {start: 146, count: 280, taps: [42, 192]},
    walk: {start: 1350, count: 173, taps: [55]},
    reverse: {start: 512, count: 173, taps: [55]},
    lift: {start: 490, count: 118, taps: [36]},
    plant: {start: 610, count: 118, taps: [36]},
    page: {start: 7740, count: 190, taps: [68]},
    typing: {start: 5940, count: 180, taps: [64], work: true},
    // 两段专注和走动休息均在镜头外真实推进。有人活动，之后没有点击回应。
    greeting: {start: 224560, count: 480, cursor: hello},
    withdraw: {start: 224560, count: 380, cursor: t => t < 316 ? hello(t) : at(450, 180)},
    focus: {start: 1, count: 584, focus: t => t < 120 && Math.floor(t / 20) % 2 === 0
        ? box(45, 60, 470, 328) : editor},
    busy: {start: 6040, count: 465, work: true, cursor: t =>
        at(1054 + 43 * Math.sin(t * .21), 587 + 14 * Math.sin(t * .13))},
    // 只挡原桌面前沿，不挡身体。一次在落座前，另一次在读到一半时短暂弹出。
    reserve: {start: 5460, count: 820, protect: t => t < 40 ? [] : [dialog]},
    menu: {start: 6100, count: 218, protect: t => t >= 54 && t < 90 ? [dialog] : []},
    blocked: {start: 6100, count: 460, protect: t => {
        if (t < 60)
            return [];
        if (t < 157)
            return [box(800, 280, 398, 350)];
        if (t < 274 && !(t >= 216 && t < 236))
            return [box(0, 350, 1280, 370)];
        return [];
    }},
};

export function visit(root, name) {
    const {start, count, taps = [], work = false, cursor, focus, protect} = scenes[name];
    const lead = intervals(0, start - 1, 15);
    const steps = intervals(start - 1, start + count - 1, 1);
    const events = [];
    const requests = steps.map(([us], i) => [us, null, 0, 0, {
        protectedAreas: protect ? protect(i) : [], focus: focus?.(i), cursor: cursor?.(i),
    }]);
    // 先在未打扰的行程上取落点。两次轻点都在同一站位，行走中只点一次。
    if (taps.length) {
        const follow = replay(root, area, [...lead, ...requests], work, lead.length);
        for (const t of taps) {
            const {x, y} = follow[t].feet;
            const point = at(x - 9, y - (name === 'page' || name === 'typing' ? 128 : 115));
            for (let i = t; i <= t + 4; i++)
                events[i] = {point, down: i < t + 4};
            events[t].kind = 'Down';
            events[t + 4].kind = 'Up';
        }
    }
    const ticks = [...lead];
    for (const [i, request] of requests.entries()) {
        ticks.push(request);
        const event = events[i];
        if (event?.kind)
            ticks.push([0, event.kind, event.point.x, event.point.y]);
    }
    const frames = replay(root, area, ticks, work, lead.length);
    let j = 0;
    return requests.map((request, i) => {
        const scene = request[4];
        const event = events[i];
        if (event?.kind)
            j++;
        const frame = frames[j++];
        if (frame.step !== start + i || (event?.kind === 'Down' && frame.activity !== 'Held'))
            throw new Error(`轻点位置或行程不符：${name} / ${i}`);
        return {frame, area, scene, cursor: event?.point ?? scene.cursor, down: event?.down,
            visible: !obstructed(frame, scene.protectedAreas)};
    });
}
