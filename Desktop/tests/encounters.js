// 审片和回归共用的输入。每段都从相同种子重新推进，绝不指定活动、表情或片号。
import {deskArea, intervals, replay} from './studio.js';

// 开始拍、总拍数。点击先按住 4 拍；走动时每次都按当时的位置重新瞄准。
const scenes = {
    smile:   {start: 27890, count: 540},
    nod:     {start: 223155, count: 570, work: true},
    fold:    {start: 1, count: 360, taps: 3, side: 1},
    again:   {start: 1, count: 540, taps: 5},
    walk:    {start: 1260, count: 390, taps: 3, moving: true},
    reverse: {start: 488, count: 540, taps: 5, moving: true},
    arrive:  {start: 1596, count: 510, taps: 5, moving: true},
    page:    {start: 7740, count: 390, taps: 3},
    scan:    {start: 6130, count: 450, taps: 5},
    key:     {start: 5888, count: 420, taps: 3, work: true},
    review:  {start: 6168, count: 510, taps: 5, work: true},
    catch:   {start: 7740, count: 360, taps: 3, grab: 157},
    catchKey: {start: 5888, count: 450, taps: 5, work: true, grab: 247},
    drag:    {start: 1, count: 600},
    pause:   {start: 113860, count: 1980},
};

// 同一手：轻提、猛晃、放慢、停住、再次拽动、放手。只插值鼠标位置。
function carry(events, {x, y}) {
    const points = [[42, 0, 0], [84, 12, -88], [100, 12, -88],
        [115, 202, -124], [134, -192, -103], [151, 176, -118], [171, -172, -88],
        [190, 172, -126], [210, -166, -124], [284, 148, -84], [353, -128, -117],
        [382, -128, -117], [400, 177, -136], [418, -177, -100], [436, 174, -128],
        [500, 0, -95], [520, 0, -95]];
    events[42] = ['Down', x, y - 166];
    for (let i = 1; i < points.length; i++) {
        const [a, u, v] = points[i - 1];
        const [b, l, h] = points[i];
        for (let j = a + 1; j <= b; j++) {
            const t = (j - a) / (b - a);
            const s = t * t * (3 - 2 * t);
            events[j] = [j === 520 ? 'Up' : 'Move', x + u + s * (l - u), y - 166 + v + s * (h - v)];
        }
    }
}

export function encounter(root, name) {
    const {start, count, taps, side = -1, moving, work = false, grab} = scenes[name];
    const events = [];
    const lead = intervals(0, start - 1, 15);
    const steps = intervals(start - 1, start + count - 1, 1);
    function run(length) {
        const ticks = [...lead];
        for (let i = 0; i < length; i++) {
            ticks.push(steps[i]);
            if (events[i])
                ticks.push([0, ...events[i]]);
        }
        return replay(root, deskArea, ticks, work).slice(lead.length);
    }

    if (taps) {
        let feet;
        for (const i of [60, 74, 88, 125, 144].slice(0, taps)) {
            if (!feet || moving)
                feet = run(i + 1).at(-1).feet;
            const xy = [feet.x + 11 * side, feet.y - (moving || name === 'fold' || name === 'again' ? 115 : 128)];
            events[i] = ['Down', ...xy];
            events[i + 4] = ['Up', ...xy];
        }
        if (grab) {
            // 还在看向打扰源，抓起、放手，在半空接住再取消。
            const x = feet.x - 11, y = feet.y - 128;
            events[grab] = ['Down', x, y];
            for (let i = 1; i <= 5; i++)
                events[grab + 4 + i] = ['Move', x - i * 14, y - i * 52];
            events[grab + 74] = ['Up', x - 70, y - 260];
            const mid = run(grab + 81).at(-1).feet;
            events[grab + 80] = ['Down', mid.x, mid.y - 115];
            events[grab + 97] = ['Cancel', 0, 0];
        }
    } else if (name === 'drag') {
        carry(events, run(43).at(-1).feet);
    }

    const frames = run(count);
    let j = 0;
    return steps.map((_, i) => {
        const before = frames[j++];
        const input = events[i];
        const frame = input ? frames[j++] : before;
        if (frame.step !== start + i || (input?.[0] === 'Down' && frame.activity !== 'Held'))
            throw new Error(`回放时间或抓取位置不符：${name} / ${i}`);
        return {frame, input, before};
    });
}
