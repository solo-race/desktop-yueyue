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
import {Renderer, WIDTH, HEIGHT, paintTail} from './render.js';

const Pet = GObject.registerClass(
class YueyuePet extends St.Widget {
    _init(renderer, input) {
        super._init({
            width: WIDTH, height: HEIGHT, visible: false,
            reactive: true, accessible_name: '月月', layout_manager: new Clutter.FixedLayout(),
        });
        this._renderer = renderer;
        this._input = input;
        this._pressed = false;
        this._tail = new St.DrawingArea({width: WIDTH, height: HEIGHT, reactive: false});
        this._body = new Clutter.Actor({reactive: false,
            content_gravity: Clutter.ContentGravity.RESIZE_FILL});
        this._body.set_pivot_point(0, 0);
        this._body.set_content_scaling_filters(Clutter.ScalingFilter.LINEAR, Clutter.ScalingFilter.LINEAR);
        this.add_child(this._tail);
        this.add_child(this._body);
        this._tail.connect('repaint', actor => {
            const cr = actor.get_context();
            try {
                if (this._image)
                    paintTail(cr, this.frame, this._image);
            } finally {
                cr.$dispose();
            }
        });
        this.connect('destroy', () => {
            this._renderer = this._image = this._texture = null;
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

    display(frame, area) {
        const image = this._renderer.prepare(frame);
        if (this._image?.pixels !== image.pixels) {
            const {pixels, width, height} = image;
            this._image = null;
            if (!this._texture) {
                this._texture = St.ImageContent.new_with_preferred_size(width, height);
                this._body.set_content(this._texture);
            }
            const context = global.stage.context.get_backend().get_cogl_context();
            if (!this._texture.set_bytes(context, pixels, Cogl.PixelFormat.RGBA_8888,
                width, height, width * 4))
                throw new Error('月月姿态纹理上传失败');
            this._body.set_size(width, height);
        }
        this._image = image;
        this.frame = frame;
        this.set_position(image.left, image.top);
        this.set_clip(area.x - image.left, area.y - image.top, area.width, area.height);
        this._body.set_scale(image.sx, image.sy);
        this._body.set_translation(image.x, image.y, 0);
        this.show();
        this._tail.queue_repaint();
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
        const renderer = new Renderer(`${this.path}/sprites`);
        try {
            this._pet = new Pet(renderer, (kind, x, y) => {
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
        if (width < 116 || height < 240) {
            this._pause();
            return;
        }
        this._area = {x, y, width, height};
        if (this._timer)
            return;
        try {
            this._pipe ??= new FramePipe(`${this.path}/bin/Desktop.dll`,
                frame => this._pet.display(frame, this._area), error => this._failed(error));
        } catch (error) {
            this._failed(error);
            return;
        }
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 33, () => {
            this._pipe.tick(this._area);
            return GLib.SOURCE_CONTINUE;
        });
        this._pipe.tick(this._area);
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
    }

    disable() {
        this._pause();
        this._pipe?.close();
        this._pipe = null;
        this._pet?.destroy();
        this._button?.destroy();
        this._pet = this._button = this._show = this._interactive = null;
    }
}
