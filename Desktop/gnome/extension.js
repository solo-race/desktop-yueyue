import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {FramePipe} from './pipe.js';
import {Renderer, WIDTH, HEIGHT, paintBehind, paintFront} from './render.js';

// 俯视时桌脚低于鞋底，模拟落脚线往上提，裁切仍用完整工作区。
const BELOW_FEET = 12;

function sprite() {
    const actor = new Clutter.Actor({visible: false, reactive: false,
        content_gravity: Clutter.ContentGravity.RESIZE_FILL});
    actor.set_pivot_point(0, 0);
    actor.set_content_scaling_filters(Clutter.ScalingFilter.LINEAR, Clutter.ScalingFilter.LINEAR);
    return actor;
}

function displaySprite(actor, image, previous) {
    if (!image) {
        actor.hide();
        return;
    }
    const {surface, width, height} = image;
    const changed = (surface ?? image.pixels) !== (previous?.surface ?? previous?.pixels);
    // 同一底图只替换眼区或指尖。不同底图即使尺寸相同也要写满整幅，
    // 只复用显存，不复用上一帧的像素。首次显示或尺寸改变则创建新纹理。
    const local = surface && surface.base === previous?.surface?.base;
    if (changed && (local || (image.reuse && width === previous?.width && height === previous?.height))) {
        const texture = actor.get_content();
        const [x, y, w, h] = local ? surface.rect : [0, 0, width, height];
        if (!texture.get_texture().set_region(0, 0, x, y, w, h, w, h,
            Cogl.PixelFormat.RGBA_8888, w * 4, local ? surface.region : image.pixels))
            throw new Error('月月纹理更新失败');
        texture.invalidate();
    } else if (changed) {
        let texture = actor.get_content();
        if (!texture) {
            texture = St.ImageContent.new_with_preferred_size(width, height);
            actor.set_content(texture);
        }
        const context = global.stage.context.get_backend().get_cogl_context();
        if (!texture.set_bytes(context, image.pixels, Cogl.PixelFormat.RGBA_8888,
            width, height, width * 4))
            throw new Error('月月图层纹理上传失败');
        actor.set_size(width, height);
    }
    actor.set_scale(image.sx, image.sy);
    if (image.angle !== previous?.angle)
        actor.set_rotation_angle(Clutter.RotateAxis.Z_AXIS, image.angle * 180 / Math.PI);
    actor.set_translation(image.x, image.y, 0);
    actor.set_opacity(Math.round((image.opacity ?? 1) * 255));
    actor.show();
}

const Pet = GObject.registerClass(
class YueyuePet extends St.Widget {
    _init(input) {
        super._init({
            width: WIDTH, height: HEIGHT, visible: false,
            reactive: true, accessible_name: '月月', layout_manager: new Clutter.FixedLayout(),
        });
        this._input = input;
        this._pressed = false;
        const drawing = paint => {
            const layer = new St.DrawingArea({width: WIDTH, height: HEIGHT, reactive: false});
            layer.connect('repaint', actor => {
                const cr = actor.get_context();
                try {
                    if (this._image)
                        paint(cr, this.frame, this._image);
                } finally {
                    cr.$dispose();
                }
            });
            return layer;
        };
        this._behind = drawing(paintBehind);
        this._front = drawing(paintFront);
        this._chair = sprite();
        this._body = sprite();
        this._desk = sprite();
        this.add_child(this._chair);
        this.add_child(this._behind);
        this.add_child(this._body);
        this.add_child(this._desk);
        this.add_child(this._front);
        this.connect('destroy', () => {
            this.frame = this._image = null;
        });

        // 只接收本体的事件；按下后由 Clutter 保持该指针序列，不抢键盘或全局鼠标。
        this.connect('button-press-event', (_, event) => {
            if (event.get_button() !== Clutter.BUTTON_PRIMARY)
                return Clutter.EVENT_PROPAGATE;
            this._pressed = true;
            input('Down', ...event.get_coords());
            return Clutter.EVENT_STOP;
        });
        this.connect('button-release-event', (_, event) => {
            if (event.get_button() !== Clutter.BUTTON_PRIMARY || !this._pressed)
                return Clutter.EVENT_PROPAGATE;
            this._pressed = false;
            input('Up', ...event.get_coords());
            return Clutter.EVENT_STOP;
        });
        for (const signal of ['enter-event', 'motion-event']) {
            this.connect(signal, (_, event) => {
                if (this._pressed && !(event.get_state() & Clutter.ModifierType.BUTTON1_MASK))
                    this.cancel();
                input('Move', ...event.get_coords());
                return Clutter.EVENT_PROPAGATE;
            });
        }
        this.connect('leave-event', () => {
            if (!this._pressed)
                input('Leave', 0, 0);
            return Clutter.EVENT_PROPAGATE;
        });
        global.stage.connectObject('notify::is-grabbed', () => {
            if (global.stage.is_grabbed && this._pressed)
                this.cancel();
        }, this);
    }

    cancel() {
        this._pressed = false;
        this._input('Cancel', 0, 0);
    }

    display(frame, image, area) {
        displaySprite(this._chair, image.chair, this._image?.chair);
        displaySprite(this._body, image, this._image);
        displaySprite(this._desk, image.desk?.layer, this._image?.desk?.layer);
        this._image = image;
        this.frame = frame;
        this.set_position(image.left, image.top);
        this.set_clip(area.x - image.left, area.y - image.top, area.width, area.height);
        this.show();
        this._behind.queue_repaint();
        this._front.visible = !!image.desk && image.desk.cue !== 'Ready';
        if (this._front.visible)
            this._front.queue_repaint();
    }

    vfunc_pick(context) {
        if (!this._image || !this.reactive || !this.should_pick(context))
            return;
        const box = new Clutter.ActorBox();
        for (const rect of this._image.boxes) {
            box.init_rect(...rect);
            this.pick_box(context, box);
        }
    }
});

export default class YueyueExtension extends Extension {
    enable() {
        this._renderer = new Renderer(`${this.path}/sprites`);
        try {
            this._pet = new Pet((kind, x, y) => {
                if (this._timer)
                    this._pipe.input(kind, x, y);
            });
            Main.layoutManager.addChrome(this._pet);
            this._button = new PanelMenu.Button(0.5, '月月');
            this._button.add_child(new St.Icon({
                icon_name: 'weather-clear-night-symbolic', style_class: 'system-status-icon',
            }));
            this._show = new PopupMenu.PopupSwitchMenuItem('显示月月', true);
            this._interactive = new PopupMenu.PopupSwitchMenuItem('鼠标互动', true);
            this._button.menu.addMenuItem(this._show);
            this._button.menu.addMenuItem(this._interactive);
            Main.panel.addToStatusArea(this.uuid, this._button);
            this._interactive.connect('toggled', (_, active) => {
                if (!active)
                    this._pet.cancel();
                this._pet.reactive = active;
            });

            const sync = () => this._sync();
            this._show.connect('toggled', sync);
            Main.overview.connectObject('showing', sync, 'hidden', sync, this._pet);
            Main.sessionMode.connectObject('updated', sync, this._pet);
            Main.layoutManager.connectObject('monitors-changed', sync, this._pet);
            global.display.connectObject('workareas-changed', sync,
                'in-fullscreen-changed', sync, this._pet);
            this._sync();
        } catch (error) {
            this.disable();
            throw error;
        }
    }

    _sync() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!this._show.state || !monitor || monitor.inFullscreen || Main.overview.visible ||
            Main.sessionMode.isLocked || !Main.sessionMode.hasWindows) {
            this._pause();
            return;
        }
        const {x, y, width, height} = Main.layoutManager.getWorkAreaForMonitor(monitor.index);
        // 左侧留出发梢，右侧留出点触弧线，并容得下贴边时向内迈的一步。
        if (width < 264 || height < 264 + BELOW_FEET) {
            this._pause();
            return;
        }
        if (this._timer) {
            if (x === this._area.x && y === this._area.y &&
                width === this._area.width && height === this._area.height)
                return;
            // 隐藏整组、丢弃旧工作区的在途帧；新锚点和裁切必须同帧切换。
            this._pause();
        }
        this._area = {x, y, width, height};
        const ground = {x, y, width, height: height - BELOW_FEET};
        try {
            this._pipe ??= new FramePipe(`${this.path}/bin/Desktop.dll`,
                (frame, image) => this._pet.display(frame, image, this._area), error => this._failed(error),
                {detectWork: true, prepare: frame => this._renderer.prepareAsync(frame)});
        } catch (error) {
            this._failed(error);
            return;
        }
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 33, () => {
            this._pipe.tick(ground);
            return GLib.SOURCE_CONTINUE;
        });
        this._pipe.tick(ground);
    }

    _failed(error) {
        this._show.state = false;
        this._pipe = null;
        Main.notifyError('月月已暂停', error.message);
    }

    _pause() {
        if (!this._timer)
            return;
        GLib.Source.remove(this._timer);
        this._timer = 0;
        this._pet.cancel();
        this._pet.hide();
        this._pipe.pause();
        this._renderer.cancel();
    }

    disable() {
        this._pause();
        this._pipe?.close();
        this._pipe = null;
        this._pet?.destroy();
        this._renderer = null;
        this._button?.destroy();
        this._pet = this._button = this._show = this._interactive = null;
    }
}
