// 仅由 shell.py 在一次性私有 Shell 中加载。实际点击下层 GTK，而非仅检查模拟命中。
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {sleep} from 'resource:///org/gnome/shell/ui/scripting.js';

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

async function until(test, label, limit = 3500) {
    const end = GLib.get_monotonic_time() + limit * 1000;
    while (GLib.get_monotonic_time() < end) {
        const result = test();
        if (result)
            return result;
        await sleep(20);
    }
    throw new Error(`等待超时：${label}`);
}

export async function run() {
    const uuid = 'yueyue@desktop.local';
    const extension = Main.extensionManager.lookup(uuid);
    const home = GLib.get_home_dir();
    check(global.backend.is_headless() && !global.backend.is_rendering_hardware_accelerated() &&
        GLib.getenv('WAYLAND_DISPLAY') === 'yueyue-lab' && GLib.getenv('GSETTINGS_BACKEND') === 'keyfile' &&
        home.startsWith('/tmp/yueyue-') && GLib.get_user_data_dir() === `${home}/data` &&
        GLib.getenv('XDG_CONFIG_HOME') === `${home}/config` &&
        extension.dir.get_path() === `${home}/share/gnome-shell/extensions/${uuid}`, '需要独立无头测试会话');
    const {windowScene} = await import(extension.dir.get_child('scene.js').get_uri());
    const host = extension.stateObj, pet = host._pet;
    const scene = () => windowScene(global, host._area);
    Main.overview.hide();
    await until(() => pet.frame, '首帧');
    const seat = global.stage.context.get_backend().get_default_seat();
    const mouse = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    const move = (x, y) => mouse.notify_absolute_motion(GLib.get_monotonic_time(), x, y);
    const button = down => mouse.notify_button(GLib.get_monotonic_time(), Clutter.BUTTON_PRIMARY,
        down ? Clutter.ButtonState.PRESSED : Clutter.ButtonState.RELEASED);
    const body = () => move(pet.frame.feet.x, pet.frame.feet.y - 140);
    // 新设备的第一个位置可能触发热角，等舞台稳定后再开始计时。
    move(850, 485);
    await sleep(250);
    Main.overview.hide();
    await until(() => !Main.overview.visible && pet.mapped && !global.stage.is_grabbed, '退出概览');
    move(890, 461);
    await until(() => pet.frame.pose.gesture.cue === 'TiltRight' && pet._image.portrait !== null, '停留后歪头');
    body();
    await until(() => pet.has_pointer, '身体拾取');
    button(true);
    await until(() => pet.frame.activity === 'Held', '抓住');
    button(false);
    await until(() => pet.frame.interactions.taps === 1, '轻点');
    check(['Acknowledge', 'SoftSmile', 'Nod'].includes(pet.frame.pose.social.kind), '未回应轻点');
    const tapped = pet.frame.step;
    print('Yueyue: dwell, tilt, pick, tap', pet.frame.pose.social.kind);
    move(18, 300);

    const fixture = Gio.File.new_for_uri(import.meta.url).get_parent().get_child('window.py');
    const client = Gio.Subprocess.new(['/usr/bin/python3', '-B', fixture.get_path()],
        Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
    const stream = new Gio.DataInputStream({base_stream: client.get_stdout_pipe()});
    async function command(name) {
        client.get_stdin_pipe().write_all(new TextEncoder().encode(name + '\n'), null);
        const result = await new Promise(resolve => stream.read_line_async(GLib.PRIORITY_DEFAULT, null,
            (_, res) => resolve(res)));
        const [reply] = stream.read_line_finish_utf8(result);
        check(reply, '测试窗口提前退出');
        return reply;
    }
    try {
        const app = await until(() => global.get_window_actors().find(a =>
            a.mapped && a.meta_window.get_pid() === Number(client.get_identifier())), 'GTK 下层窗口');
        app.meta_window.move_frame(true, 335, 85);
        app.meta_window.activate(global.get_current_time());
        await until(() => scene().focus?.x === 335, '焦点窗');
        host._interactive.toggle();
        body();
        await sleep(100);
        button(true);
        await sleep(50);
        button(false);
        await sleep(100);
        check(!pet.reactive && await command('count') === 'clicks:W', '禁用后未穿透到 GTK');
        host._interactive.toggle();
        await command('popup');
        await until(() => scene().protectedAreas.length === 1 && !pet.opacity, 'GTK 弹出菜单保护');
        await command('drop');
        await until(() => !scene().protectedAreas.length, '菜单关闭');
        // 利用实际让位的路程，不等随机出门。等上次回应冷却后轻点，确认
        // Shell 真正显示的是迈步当拍的侧头，而不是只在管道里收到一个动作名。
        await until(() => pet.opacity && pet.frame.step > tapped + 120 &&
            pet.frame.pose.travel.clip === 'Stride' && pet.frame.velocity.x < 0 &&
            pet.frame.feet.x - pet.frame.plan.targetX > 120, '左行途中', 15000);
        body();
        await until(() => pet.has_pointer, '走路拾取');
        button(true);
        await until(() => pet.frame.activity === 'Held', '按住走路姿态');
        const from = pet.frame.feet.x;
        button(false);
        await until(() => pet.frame.pose.gesture.cue === 'Glance' && pet.frame.pose.gesture.amount === 1,
            '行走侧头');
        const {index, portrait} = pet._image;
        check(pet.frame.activity === 'Walking' && pet.frame.feet.x < from &&
            portrait === host._renderer.atlas.reactions.clips[`Glance:${index}`][4], '侧头时停步或步相不符');
        print('Yueyue: walking tap, Glance on moving stride', index);
        move(18, 300);
        await until(() => pet.opacity && pet.frame.footprint.right < 335, '走出焦点窗口', 15000);
        print('Yueyue: pass-through, GTK popover, focus exit');

        body();
        await until(() => pet.has_pointer, '重新拾取');
        button(true);
        await until(() => pet.frame.activity === 'Held', '再次抓住');
        move(pet.frame.feet.x, pet.frame.feet.y - 186);
        await until(() => !pet.frame.grounded, '提起');
        await command('open');
        await until(() => scene().protectedAreas.length === 1 && !pet.opacity, '模态输入框');
        button(false);
        await sleep(150);
        move(544, 434);
        await sleep(100);
        button(true);
        await sleep(60);
        button(false);
        await sleep(100);
        check(pet.mapped && !pet.opacity && await command('count') === 'clicks:WD', '模态框未收到点击');
        await command('close');
        await until(() => !scene().protectedAreas.length, '对话框关闭');
        await sleep(350);
        check(!pet.opacity, '过早重现');
        await until(() => pet.opacity, '稳定后恢复');
        const {grabs, releases, lastRelease} = pet.frame.interactions;
        check(grabs === 3 && releases === 3 && lastRelease === 'Place', '弹窗期间丢失或吞掉松手');
        host._button.menu.open();
        await until(() => global.stage.is_grabbed && scene().protectedAreas.length === 1, 'Shell 菜单');
        host._button.menu.close();
        host._show.toggle();
        await until(() => !pet.mapped, '暂停');
        host._show.toggle();
        await until(() => pet.mapped, '继续');
        print('Yueyue: lift, modal entry, release, stable recovery, Shell menu, pause');

        // 仅修改本次临时会话刚写出的存档。在 GTK 菜单已经打开时重新启用，
        // 保护区只压住读书的桌沿，不碰人物或椅子。首帧也不应亮一下再消失。
        const pipe = host._pipe;
        Main.extensionManager.disableExtension(uuid);
        await until(() => !host._pet && !host._pipe && !host._timer, '卸载');
        await pipe.close();
        const memory = `${home}/data/yueyue/memory.json`;
        const archive = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(memory)[1]));
        Object.assign(archive.snapshot, {focus: 'Read', segmentTicks: 600, routineTicks: 2460,
            deskTicks: 2460, freeTicks: 0});
        GLib.file_set_contents(memory, JSON.stringify(archive));
        await command('edge');
        const edge = await until(() => scene().protectedAreas[0], '仅遮挡桌沿的菜单');
        check(edge.x > 748 && edge.x < 776 && edge.y + edge.height > 590, '菜单未落在桌沿');
        Main.extensionManager.enableExtension(uuid);
        const started = await until(() => host._pipe?._sentAt, '重新启用');
        await until(() => host._pipe._sentAt > started, '首个请求已完成');
        check(!host._pet.mapped && !host._pet.frame, '恢复时穿过弹窗显示了桌子');
        await command('drop');
        const book = await until(() => host._pet.frame, '菜单关闭后继续读书');
        check(book.activity === 'Reading' && book.pose.desk.motion === 'Scan' &&
            book.feet.x === 640 && host._pet._image.desk.item === 'Book' && host._pet._image.chair,
        '短菜单打断了原页或没有恢复桌椅');
        print('Yueyue: startup protected at desk edge, resumed reading');
    } finally {
        client.get_stdin_pipe().close(null);
        await client.wait_check_async(null);
    }
    print('Yueyue: isolated Shell passed');
}
