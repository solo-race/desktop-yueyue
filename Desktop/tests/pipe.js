import GLib from 'gi://GLib';

import {FramePipe} from '../gnome/pipe.js';

const area = {x: 0, y: 0, width: 1280, height: 720};
const frames = [];
const errors = [];
const directory = GLib.dir_make_tmp('yueyue-pipe-XXXXXX');
const memory = `${directory}/memory.json`;
const start = () => new FramePipe(ARGV[0], frame => frames.push(frame), error => errors.push(error),
    {detectWork: true, memoryFile: memory});
const pipe = start();

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

function delay(ms) {
    return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
        resolve();
        return GLib.SOURCE_REMOVE;
    }));
}

async function receive() {
    const end = GLib.get_monotonic_time() + 5_000_000;
    while (!frames.length && !errors.length) {
        check(GLib.get_monotonic_time() < end, '回帧超时');
        await delay(5);
    }
    if (errors.length)
        throw errors[0];
    return frames.shift();
}

try {
    pipe.tick(area);
    pipe.input('Down', 640, 610);
    pipe.input('Move', 940, 370);
    for (let i = 0; i < 1000; i++)
        pipe.tick(area);
    const first = await receive();
    check(first.step === 0 && first.activity === 'Idle', '首帧不应混入在途时的输入');
    await delay(300);
    check(!frames.length, '在途时不能积压请求');
    pipe.tick(area);
    const held = await receive();
    check(held.activity === 'Held' && held.step === 15, '积压时间最多推进 250 ms');
    check(held.feet.x === 940 && held.feet.y === 480 && held.pose.reaction.kind === 'Struggle' &&
        held.pose.reaction.effort > 0, '一步拖出身体后仍要跟手并开始挣扎');

    pipe.input('Up', 940, 370);
    pipe.pause();
    await delay(300);
    pipe.tick(area);
    const resumed = await receive();
    check(resumed.step === held.step && resumed.interactions.lastRelease === 'Cancel',
        '暂停时应丢弃待发输入，恢复时取消原抓取且不追帧');

    pipe.input('Down', 940, 370);
    for (let i = 0; i < 500; i++)
        pipe.input('Move', 940 + i / 10, 370 - i / 5);
    pipe.input('Up', 990, 270);
    pipe.tick(area);
    const released = await receive();
    check(released.activity !== 'Held' && released.interactions.grabs === 2 &&
        released.interactions.releases === 2 && released.interactions.lastRelease !== 'Cancel',
        '高频拖动不能挤掉按下或松开');
    pipe.tick(area);
    pipe.pause();
    await pipe._flight;
    check(!frames.length, '暂停后不应投递已经过期的帧');
    pipe.tick({x: -1280, y: -180, width: 900, height: 600});
    const changed = await receive();
    check(changed.feet.x < -380 && changed.feet.y <= 420 && changed.pose.rest.clip === 'None',
        '切换工作区后不能使用旧锚点或残留道具');
    pipe.tick(area);
} finally {
    await pipe.close();
}
check(pipe._process.get_successful() && !frames.length && !errors.length,
    '关闭时应完成在途 I/O、停止回调且子进程正常退出');
check(GLib.file_test(memory, GLib.FileTest.IS_REGULAR), '正常关闭应保存到测试目录');

// 快速抛出后，画面可能还停在松手前，或者下一帧仍在读图。
// 接住不应漏掉，也不能把这段飞行当成第二次甩动。
for (const shownActivity of ['Held', 'Falling', '在途']) {
    const toss = start();
    try {
        toss.tick(area);
        await receive();
        toss.input('Down', 640, 610);
        toss.input('Move', 900, 310);
        if (shownActivity !== 'Held')
            toss.input('Up', 930, 310);
        toss.tick(area);
        const shown = await receive();
        if (shownActivity === 'Held') {
            check(shown.activity === 'Held', '未显示抓住的画面');
            toss.input('Up', 930, 310);
        } else {
            check(shown.activity === 'Falling' && shown.interactions.lastRelease === 'Toss', '未开始抛落');
        }
        const {x, y} = shown.feet;
        await delay(83);
        const pending = shownActivity === '在途';
        if (pending)
            toss.tick(area);
        toss.input('Move', x - 22, y - 142);
        toss.input('Down', x - 22, y - 142);
        if (pending)
            check((await receive()).feet.x > x + 40, '在途帧未飞出原命中区');
        toss.tick(area);
        const caught = await receive();
        check(caught.activity === 'Held' && caught.interactions.grabs === 2 &&
            caught.feet.x === x && caught.feet.y === y, `没有在画面上接住月月：${shownActivity}`);
        toss.input('Up', x - 22, y - 142);
        toss.tick(area);
        const drop = await receive();
        check(drop.interactions.lastRelease === 'Place' && drop.interactions.roughs === 1,
            '接住后原地松手不应继承飞行速度');
    } finally {
        await toss.close();
    }
}

// 冷读也占用唯一的在途名额。换工作区、停用时，迟到的贴图不能重新点亮旧画面。
let finish, requests = 0;
const loading = new FramePipe(ARGV[0], (frame, image) => frames.push([frame, image]),
    error => errors.push(error), {memoryFile: memory, prepare: frame => {
        requests++;
        return new Promise(resolve => { finish = () => resolve(frame.feet.x); });
    }});
async function waitForRead() {
    const end = GLib.get_monotonic_time() + 5_000_000;
    while (!finish) {
        check(!errors.length && GLib.get_monotonic_time() < end, '等待贴图请求超时');
        await delay(5);
    }
    const release = finish;
    finish = null;
    return release;
}
try {
    loading.tick(area);
    const first = await waitForRead();
    for (let i = 0; i < 20; i++)
        loading.tick(area);
    loading.pause();
    first();
    await loading._flight;
    check(requests === 1 && !frames.length, '暂停时不应投递迟到的贴图或重发模拟请求');
    loading.tick({...area, x: -1280});
    const next = await waitForRead();
    next();
    const [frame, image] = await receive();
    check(image === frame.feet.x && image < 0 && requests === 2, '恢复后贴图和工作区不同步');
    loading.tick(area);
    const last = await waitForRead();
    const stopped = loading.close();
    last();
    await stopped;
} finally {
    finish?.();
    await loading.close();
}
check(loading._process.get_successful() && !frames.length && !errors.length,
    '等待贴图时关闭不应再绘制');

const missing = new Error('动作块读取失败');
const broken = new FramePipe(ARGV[0], frame => frames.push(frame), error => errors.push(error),
    {memoryFile: memory, prepare: async () => { throw missing; }});
broken.tick(area);
await broken._flight;
await broken.close();
check(broken._process.get_successful() && !frames.length && errors.length === 1 && errors.pop() === missing,
    '读图失败只通知一次，不能投递缺图帧');

// 故意发送非法工作区，子进程会在 stderr 明确拒绝第一行。
const invalid = start();
invalid.tick({...area, width: 0});
const failure = await receive().catch(error => error);
invalid.tick(area);
await invalid.close();
check(invalid._process.get_exit_status() === 2 && errors.length === 1 && failure === errors[0] &&
    !frames.length, '子进程失败只通知一次且不再收发');

// 在这个测试自己启动的进程上模拟卡死，验证关闭不依赖下一次主循环 tick。
const stalled = start();
stalled._process.send_signal(19); // SIGSTOP on Ubuntu amd64
stalled.tick(area);
await stalled.close();
check(stalled._process.get_if_signaled() && stalled._process.get_term_sig() === 9 &&
    !frames.length && errors.length === 1, '关闭时应回收卡死的子进程，不能再回调');
GLib.unlink(memory);
GLib.rmdir(directory);
print('GJS ↔ Desktop: backpressure, drag, pause, shutdown and failure passed');
