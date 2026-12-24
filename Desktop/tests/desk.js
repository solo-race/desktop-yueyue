// 在打包目录中取真实回帧，只在内存对照几个关键采样，不导出动作或预览。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import {Renderer, WIDTH, HEIGHT, paintPet, replay} from './studio.js';

const [root] = ARGV;
const renderer = new Renderer(`${root}/sprites`);
const area = {x: -1280.25, y: -53.25, width: 1280, height: 720};
const {Align, Sit} = renderer.atlas.clips;

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

function composite(frame, image, scale) {
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH * scale, HEIGHT * scale);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    paintPet(cr, frame, image);
    cr.$dispose();
    const pixbuf = Gdk.pixbuf_get_from_surface(surface, 0, 0, WIDTH * scale, HEIGHT * scale);
    surface.finish();
    return pixbuf.get_pixels();
}

// 只统计合成后仍然可见的差异，不能把藏在裙后、越过脚下或被裁掉的提示当作可读。
function visible(frame, image, scale, without, minimum) {
    const actual = composite(frame, image, scale);
    const other = composite(frame, {...image, desk: without}, scale);
    let count = 0;
    for (let i = 0; i < actual.length; i += 4) {
        if (actual[i + 3] <= 50 || Math.max(Math.abs(actual[i] - other[i]),
            Math.abs(actual[i + 1] - other[i + 1]), Math.abs(actual[i + 2] - other[i + 2]),
            Math.abs(actual[i + 3] - other[i + 3])) <= 40)
            continue;
        const x = image.left + (i / 4 % (WIDTH * scale) + .5) / scale - frame.feet.x;
        const y = image.top + (Math.floor(i / 4 / (WIDTH * scale)) + .5) / scale - frame.feet.y;
        check(x >= -96 && x <= 108 && y >= -240 && y < .5, `桌前道具超出就位空间：${x}, ${y}`);
        count++;
    }
    check(count >= minimum * scale ** 2, `桌具或提示被遮挡：${frame.step} / ${count} @ ${scale}×`);
}

function examine(work) {
    // 仅在召唤、首次循环、起身和撤物附近加密到 3 拍一采样。
    const wait = seconds => Array(4 * seconds).fill([250_000]);
    const detail = seconds => Array(20 * seconds).fill([50_000]);
    const ticks = [...wait(90), ...detail(55), ...wait(1745), ...detail(45)];
    const frames = replay(root, area, ticks, work);
    const item = work ? 'Computer' : 'Book';
    const at = (activity, tick) => {
        const f = frames.find(s => s.activity === activity && s.pose.rest.tick === tick &&
            s.plan.intent === (work ? 'Work' : 'Read'));
        check(f, `没有采到 ${item} / ${activity}:${tick}`);
        return f;
    };
    const inspect = f => {
        const image = renderer.prepare(f);
        const {desk} = image;
        check(image.chair?.opacity === 1 && !image.spell && desk?.item === item &&
            desk.crown === renderer.atlas.chair.crown &&
            Math.abs(image.left + desk.x + 216 * desk.scale - f.feet.x) < .001 &&
            Math.abs(image.top + desk.y + 562 * desk.scale - f.feet.y) < .001, '桌具与椅子或脚下投影不一致');
        const bare = renderer.prepare({...f, pose: {...f.pose, desk: {item: 'None'}}});
        check(bare.index === image.index && JSON.stringify(bare.boxes) === JSON.stringify(image.boxes),
            '桌具改变了身体或参与鼠标命中');
        return image;
    };

    // 正反两程对应的进度应能互换。倒序取样，不能依赖之前的绘制或收到每个事件。
    for (const [tick, cue, min] of [[9, 'Relay', 10], [27, 'Legs', 90], [42, 'Top', 400], [57, 'Item', 900]]) {
        const cleared = inspect(at('Clearing', 66 - tick));
        const f = at('Furnishing', tick);
        const image = inspect(f);
        check(image.index === Align[12] && cleared.index === image.index &&
            image.desk.cue === cue && image.desk.amount === .5 &&
            JSON.stringify(image.desk) === JSON.stringify(cleared.desk), `召唤与回收不对称：${cue}`);
        for (const scale of [1, 2])
            visible(f, image, scale, null, min);
    }
    const glow = at('Furnishing', 66);
    const full = inspect(glow);
    check(full.desk.cue === 'Glow' && inspect(at('SittingDown', 0)).desk.cue === 'Ready' &&
        inspect(at('StandingUp', 222)).desk.cue === 'Ready', '落座前未织好或站直前已撤除');
    const action = work ? 'Working' : 'Reading';
    // 桌板本身也占很多像素，另在露出的右半页和显示器中央核对纸色与深蓝底。
    const reach = at(action, 0);
    const seated = inspect(reach);
    const {x, y, scale} = seated.desk;
    const rgba = composite(reach, seated, 1);
    let distinct = 0;
    for (let row = Math.ceil(y + (work ? 276 : 327) * scale); row < y + (work ? 309 : 367) * scale; row++) {
        for (let col = Math.ceil(x + 361 * scale); col < x + 396 * scale; col++) {
            const i = (row * WIDTH + col) * 4;
            if (rgba[i + 3] > 240 && (work ? rgba[i] < 50 && rgba[i + 2] > 60 : rgba[i] > 224 && rgba[i + 1] > 200))
                distinct++;
        }
    }
    check(distinct > 80, `${item} 缺少可见的书页或屏幕`);
    const phases = work ? [[69, 'Type'], [390, 'Review']] : [[1854, 'TurnPage']];
    if (!work) {
        // 手还在探向书页或已经落页时，不应继续显示过脊亮边。
        for (const tick of [1812, 1896]) {
            const f = at(action, tick);
            const image = inspect(f);
            const bare = composite(f, {...image, desk: {...image.desk, motion: 'None'}}, 1);
            check(composite(f, image, 1).every((v, i) => v === bare[i]), '亮边与夹页、落页错拍');
        }
    }
    for (const [tick, motion] of [...phases, [null, 'Hold']]) {
        const f = tick === null ? at('Stretching', 90) : at(action, tick);
        const image = inspect(f);
        check(image.index === (tick === null ? Align[12] : Sit[89]) &&
            image.desk.motion === motion, `身体或提示不符：${motion}`);
        for (const scale of [1, 2]) {
            visible(f, image, scale, null, 2000);
            visible(f, image, scale, {...image.desk, motion: 'None'}, 10);
        }
        if (motion === 'Hold')
            continue; // 抓起伸腰已由模拟逐拍覆盖，不为此重复回放半小时。
        const held = replay(root, area, [
            ...ticks.slice(0, frames.indexOf(f) + 1), [0, 'Down', f.feet.x, f.feet.y - 115],
            [250_000], [0, 'Move', f.feet.x + 40, f.feet.y - 115],
        ], work).slice(-2);
        const paused = inspect(held[0]);
        const detached = renderer.prepare(held[1]);
        check(held[0].activity === 'Held' && image.index === paused.index &&
            JSON.stringify(paused.desk) === JSON.stringify(image.desk) &&
            detached.index === image.index && !detached.desk && !detached.spell && !detached.chair,
        `按住时丢帧或拖走后仍有道具：${motion}`);
    }
    const fade = renderer.prepare(at('Clearing', 75));
    const left = renderer.prepare(at('Departing', 0));
    check(!fade.desk && Math.abs(fade.chair.opacity - .4) < .001 &&
        !left.desk && !left.chair && !left.spell, '未先收桌、后撤椅，或离开后有残留');
    print(`${item}: 1×/2× weave, cues, anchors, body-only picking, hold, detach and reverse removal passed`);
}

examine(false);
examine(true);
