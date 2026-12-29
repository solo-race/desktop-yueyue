// 使用 profile.py 的私有环境，只初始化无头后端。指针、显示器、下层窗口均在本进程内。
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import System from 'system';

import {connectPointer, setCovered} from '../gnome/pointer.js';

const Plugin = GObject.registerClass(class Plugin extends Meta.Plugin {});
const context = Meta.create_context('YueyuePointer');
context.set_plugin_gtype(Plugin.$gtype);
const [ok] = context.configure(['YueyuePointer', '--headless', '--wayland', '--no-x11',
    '--virtual-monitor=1280x720']);
if (!ok || !context.setup() || !context.get_backend().is_headless() ||
    context.get_backend().is_rendering_hardware_accelerated())
    throw new Error('需要独立无屏软件渲染后端');

// 模拟角色左右各有十个像素透明边。使用真实的拾取栈、隐式捕获和交叉事件。
const Target = GObject.registerClass(class Target extends St.Widget {
    vfunc_pick(pick) {
        if (!this.opacity || !this.reactive || !this.should_pick(pick))
            return;
        const box = new Clutter.ActorBox();
        box.init_rect(10, 0, 40, 200);
        this.pick_box(pick, box);
    }
});

async function exercise() {
    const stage = context.get_backend().get_stage();
    const seat = stage.context.get_backend().get_default_seat();
    const mouse = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    const behind = new Clutter.Actor({width: 1280, height: 720, reactive: true});
    const pet = new Target({width: 60, height: 200, x: 600, y: 500, reactive: true});
    const events = [];
    behind.connect('button-press-event', () => {
        events.push('Behind');
        return Clutter.EVENT_STOP;
    });
    // 用同一虚拟鼠标重现原生窗口抢先处理移动、松手，以及后续按键到不了本体。
    let intercept = false;
    const filter = stage.connect('captured-event', (_, event) => intercept &&
        (event.type() === Clutter.EventType.MOTION || event.type() === Clutter.EventType.BUTTON_RELEASE));
    pet.connect('button-press-event', () => intercept);
    const tracker = context.get_backend().get_cursor_tracker();
    const syncPointer = connectPointer(pet, stage, tracker, (kind, x, y) => events.push(
        kind === 'Cancel' || kind === 'Leave' ? kind : `${kind}(${x},${y})`));
    stage.add_child(behind);
    stage.add_child(pet);
    stage.show();

    const frame = () => new Promise(resolve => {
        const id = stage.connect('after-update', () => {
            stage.disconnect(id);
            resolve();
        });
        stage.schedule_update();
    });
    const move = (x, y) => () => mouse.notify_absolute_motion(GLib.get_monotonic_time(), x, y);
    const button = state => () => mouse.notify_button(GLib.get_monotonic_time(), Clutter.BUTTON_PRIMARY, state);
    const down = button(Clutter.ButtonState.PRESSED);
    const up = button(Clutter.ButtonState.RELEASED);
    const burst = (...steps) => () => steps.forEach(step => step());
    async function run(...steps) {
        events.length = 0;
        for (const step of steps) {
            step();
            // 等输入派发和后续重拾取，不按机器速度猜睡眠时长。
            await frame();
            await frame();
            syncPointer();
        }
    }
    function expect(expected) {
        if (events.join(' ') !== expected)
            throw new Error(`预期 ${expected}，实际 ${events.join(' ')}`);
    }

    let grab;
    try {
        await frame();
        await run(move(604, 560), down, up);
        expect('Behind');
        await run(move(620, 560));
        // 同一刷新周期内按下并拖出，Mutter 会先交付离开，再派发原点击。
        await run(burst(down, move(910, 365)), move(300, 200), up);
        expect('Leave Down(620,560) Move(910,365) Move(300,200) Up(300,200) Leave');
        await run(move(620, 560));
        await run(burst(move(605, 560), down, up)); // 先离开才按下：不可截走下层的点击。
        expect('Leave Behind');
        await run(move(620, 560));
        await run(down, move(900, 350), () => pet.set_position(880, 300), move(910, 365), move(300, 200), up);
        expect('Down(620,560) Move(900,350) Move(910,365) Move(300,200) Up(300,200) Leave');

        await run(move(920, 365));
        await run(() => pet.reactive = false, down, up);
        expect('Cancel Behind');
        await run(() => pet.reactive = true);
        await run(down, up); // 不移动鼠标也应重新命中，不能仍由下层接收。
        expect('Down(920,365) Up(920,365)');
        await run(down, () => setCovered(pet, true));
        if (!syncPointer() || !pet.mapped || pet.has_pointer)
            throw new Error('临时遮挡须保留原手势、撤销拾取');
        await run(move(913, 384), up, down, up);
        expect('Move(913,384) Up(913,384) Leave Behind');
        if (syncPointer())
            throw new Error('已松手仍占用指针');
        await run(() => setCovered(pet, false));
        await run(down, up);
        expect('Down(913,384) Up(913,384)');
        await run(move(920, 365));
        await run(down, () => pet.reactive = false, move(930, 380), move(1020, 517), up);
        expect('Down(920,365) Cancel');
        await run(() => pet.reactive = true, move(910, 440));
        await run(down, () => pet.hide(), up);
        expect('Down(910,440) Cancel');
        await run(() => pet.show());
        await run(down, () => grab = stage.grab(behind), move(830, 200), up);
        expect('Down(910,440) Cancel');
        grab.dismiss();
        grab = null;
        await run(move(920, 365));
        await run(down, up);
        expect('Down(920,365) Up(920,365)');

        intercept = true;
        await run(down, move(300, 200), move(430, 315), up);
        expect('Down(920,365) Move(300,200) Move(430,315) Up(430,315) Leave');
        await run(move(920, 365));
        await run(burst(down, move(300, 200), up));
        expect('Leave Down(920,365) Up(300,200) Leave');
        await run(move(920, 365));
        await run(down, up, down, up);
        expect('Down(920,365) Up(920,365) Down(920,365) Up(920,365)');
        // 松手被原生窗口截走，下一次点击也可能由它直接处理。不能等下一拍模拟才结束。
        await run(down, move(300, 204));
        up();
        await frame();
        await frame();
        expect('Down(920,365) Move(300,204) Up(300,204) Leave');
        await run(move(920, 365));
        // 原生窗口截走松手，下一次按下早于下一拍。下层拖动不能带着月月走。
        await run(down, move(300, 204), burst(up, down), move(318, 427), up);
        expect('Down(920,365) Move(300,204) Up(300,204) Leave Behind');
        await run(move(920, 365));
        await run(down, move(300, 204), burst(up, move(920, 365), down), up);
        expect('Down(920,365) Move(300,204) Up(300,204) Down(920,365) Up(920,365)');
    } finally {
        stage.disconnect(filter);
        grab?.dismiss();
        pet.destroy();
        behind.destroy();
    }
}

await exercise();
System.gc();
print('Mutter: drag, pass-through, re-enable, cover, hide, modal grab and lost events passed');
