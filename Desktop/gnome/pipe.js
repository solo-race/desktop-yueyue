import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export class FramePipe {
    constructor(dllPath, onFrame, onError, {detectWork = false, memoryFile, prepare} = {}) {
        const argv = ['/usr/bin/dotnet', dllPath];
        if (detectWork)
            argv.push('--detect-work');
        argv.push('--live');
        if (memoryFile)
            argv.push(memoryFile);
        this._process = Gio.Subprocess.new(argv,
            Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
        this._stdin = this._process.get_stdin_pipe();
        this._stdout = this._process.get_stdout_pipe();
        this._onFrame = onFrame;
        this._onError = onError;
        this._prepare = prepare;
        this._inputs = [];
        this._reset = true;
        this._closing = null;
        this._flight = null;
    }

    input(kind, x, y) {
        if (this._inputs.length === 64) {
            // 高频拖动优先丢旧采样；连按溢出则取消手势，不能丢掉松手。
            const move = this._inputs.findIndex(event => event.kind === 'Move');
            if (move >= 0)
                this._inputs.splice(move, 1);
            else
                this.pause();
        }
        const sample = {kind, x, y, offsetUs: GLib.get_monotonic_time()};
        if (kind === 'Down' && this._pickStep !== undefined)
            sample.pickStep = this._pickStep;
        this._inputs.push(sample);
    }

    pause() {
        this._reset = true;
        this._pickStep = undefined;
        this._inputs = [];
        this.input('Cancel', 0, 0);
        this.input('Leave', 0, 0);
    }

    tick(area) {
        if (this._closing)
            return;
        const now = GLib.get_monotonic_time();
        if (this._flight) {
            if (now - this._sentAt > 5_000_000)
                this._fail(new Error('桌面模拟进程超过 5 秒未回帧'));
            return;
        }

        const start = this._reset ? now : Math.max(this._sentAt, now - 250_000);
        this._sentAt = now;
        this._reset = false;
        const inputs = this._inputs;
        this._inputs = [];
        for (const event of inputs)
            event.offsetUs = Math.max(0, event.offsetUs - start);

        this._flight = this._exchange({elapsedUs: now - start, area, inputs})
            .then(async frame => {
                if (this._closing || this._reset)
                    return;
                // 素材读取也算在途，不能让后到的图覆盖新工作区或恢复后的第一帧。
                const image = await this._prepare?.(frame);
                if (!this._closing && !this._reset) {
                    // 松手和再抓可能都在下一次回帧之前。按画面接住，保留实际按下时间。
                    this._pickStep = ['Held', 'Falling', 'Sliding'].includes(frame.activity)
                        ? frame.step : undefined;
                    this._onFrame(frame, image);
                }
            })
            .finally(() => this._flight = null)
            .catch(error => this._fail(error));
    }

    async _exchange(request) {
        const bytes = new TextEncoder().encode(JSON.stringify(request) + '\n');
        const written = await new Promise(resolve => this._stdin.write_all_async(
            bytes, GLib.PRIORITY_DEFAULT, null, (_, result) => resolve(result)));
        this._stdin.write_all_finish(written);

        // 一问一答，限制单帧大小，兼容管道分段读取。
        const buffer = new Uint8Array(4096);
        let used = 0;
        while (used < buffer.length) {
            const read = await new Promise(resolve => this._stdout.read_bytes_async(
                buffer.length - used, GLib.PRIORITY_DEFAULT, null, (_, result) => resolve(result)));
            const chunk = this._stdout.read_bytes_finish(read);
            if (!chunk.get_size())
                throw new Error('桌面模拟进程在回帧前退出');
            buffer.set(chunk.get_data(), used);
            used += chunk.get_size();
            if (buffer[used - 1] === 10)
                return JSON.parse(new TextDecoder().decode(buffer.subarray(0, used)));
        }
        throw new Error('桌面模拟回帧超过 4 KiB');
    }

    _fail(error) {
        if (this._closing)
            return;
        this.close();
        this._onError(error);
    }

    close() {
        return this._closing ??= this._shutdown();
    }

    async _shutdown() {
        // 让在途帧结束后发送 EOF。无响应时也不能让进程留在桌面会话里。
        let timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1000, () => {
            timer = 0;
            this._process.force_exit();
            return GLib.SOURCE_REMOVE;
        });
        await this._flight;
        this._stdin.close_async(GLib.PRIORITY_DEFAULT, null, null);
        this._stdout.close_async(GLib.PRIORITY_DEFAULT, null, null);
        const result = await new Promise(resolve =>
            this._process.wait_async(null, (_, res) => resolve(res)));
        this._process.wait_finish(result);
        if (timer)
            GLib.Source.remove(timer);
    }
}
