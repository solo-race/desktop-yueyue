import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {FramePipe} from './pipe.js';
import {Renderer, WIDTH, HEIGHT, FOOT_X, FOOT_Y} from './render.js';

const Pet = GObject.registerClass(
class YueyuePet extends St.DrawingArea {
    _init(renderer, input) {
        super._init({
            width: WIDTH, height: HEIGHT, visible: false,
            reactive: true, accessible_name: '月月',
        });
        this._renderer = renderer;
        this._input = input;
        this._pressed = false;
        this.connect('repaint', () => {
            const cr = this.get_context();
            try {
                if (this.frame)
                    renderer.draw(cr, this.frame);
            } finally {
                cr.$dispose();
            }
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
        this.frame = frame;
        this._boxes = this._renderer.pickBoxes(frame);
        const x = Math.round(frame.feet.x) - FOOT_X;
        const y = Math.round(frame.feet.y) - FOOT_Y;
        this.set_position(x, y);
        this.set_clip(area.x - x, area.y - y, area.width, area.height);
        this.show();
        this.queue_repaint();
    }

    vfunc_pick(context) {
        if (!this.frame || !this.reactive || !this.should_pick(context))
            return;
        const box = new Clutter.ActorBox();
        for (const rect of this._boxes) {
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
