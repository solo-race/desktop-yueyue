// 只生成输入，不在被测进程里常驻整条路线。每个窗口从种子 27 重新推进。
import {deskArea, intervals, replay} from './studio.js';
import {encounter} from './encounters.js';
import {visit} from './visits.js';

const [root, ...selected] = ARGV;
const want = name => !selected.length || selected.includes(name);

function window(name, start, end, work = false) {
    if (!want(name))
        return;
    const lead = intervals(0, start, 15);
    const frames = replay(root, deskArea, [...lead, ...intervals(start, end, 2)], work);
    for (const frame of frames.slice(lead.length))
        print(name, JSON.stringify(frame));
}

function interactions(name, scenes) {
    if (!want(name))
        return;
    for (const scene of scenes) {
        for (const {frame} of encounter(root, scene)) {
            if (frame.step % 2 === 0)
                print(name, JSON.stringify(frame));
        }
    }
}

window('idle', 0, 484);
if (want('social')) {
    for (const name of ['approach', 'left', 'above', 'taps', 'walk', 'reverse', 'lift', 'plant',
        'page', 'typing', 'greeting', 'withdraw', 'busy', 'reserve']) {
        for (const {frame, visible} of visit(root, name)) {
            if (visible && frame.step % 2 === 0)
                print('social', JSON.stringify(frame));
        }
    }
}
window('walk', 484, 1732);
window('read', 5978, 8020);
window('work', 5871, 6811, true);
interactions('interrupt', ['again', 'walk', 'reverse', 'page', 'scan', 'key', 'review']);
interactions('drag', ['drag', 'catch', 'catchKey']);
// 休息、召唤、布桌，以及半小时后两种退场。窗口之间为刻意的冷切，不是连续故事。
window('switch', 1896, 3036);
for (const work of [false, true]) {
    const start = work ? 5873 : 5980;
    window('switch', start - 540, start + 240, work);
    window('switch', start + 107760, start + 108540, work);
}
interactions('switch', ['smile', 'nod']);

// 仅显式选用的定点压力对照，不混入自然行程。均取自上面的真实待机，
// 首张平视后，重复半闭、闭、半闭、平视、左、右、半闭、平视。
if (selected.includes('blink')) {
    const frames = replay(root, deskArea, intervals(0, 234, 2), false);
    const emit = step => print('blink', JSON.stringify(frames[step / 2 - 1]));
    emit(2);
    for (let i = 0; i < 250; i++) {
        for (const step of [168, 170, 172, 224, 234, 130, 168, 2])
            emit(step);
    }
}
