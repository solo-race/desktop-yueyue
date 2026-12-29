using static Yueyue.Activity;
using static Yueyue.ReactionKind;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int SmileTicks = 96, ShakeTicks = 180;
    private readonly Random moodRandom;
    private int nextPassage, recentTaps;
    private long lastTap, quietUntil;
    private Reaction reaction;
    private bool insist;

    private bool Warning => reaction.Kind is Fold or LookBack or Bookmark or HandsOff;
    // -1 只是请求收步、松键或停页，不在尚未到达的姿态上抢播反应。
    private Reaction CurrentReaction => activity == Held && drag.Rough ? DragReaction
        : reaction.Tick < 0 ? default : reaction;

    private void TickFeeling()
    {
        if (Warning) return;
        if (reaction.Kind != None)
        {
            int length = reaction.Kind == Smile ? SmileTicks : ReviewTicks;
            reaction = reaction.Tick + 1 < length ? reaction with { Tick = reaction.Tick + 1 } : default;
        }

        if (activity == Reading)
        {
            // 按读进去的时间抽一段情节，错开整页周期。等读完插画、进入正文行首；
            // 行内用完微笑和淡出，不占用翻页、换行或下一次机会。
            if (age == 0) nextPassage = PassageDelay();
            if (age < nextPassage) return;
            var page = SampleDesk(activity, age);
            if (page.Motion != DeskMotion.Scan || page.Tick < 310 || (page.Tick - 180) % 130 != 12)
                return;
            nextPassage = age + PassageDelay();
            if (!Attentive && displeasure == 0 && moodRandom.Next(3) != 0)
                reaction = new(Smile, 0);
        }
        // 只有整段工作末尾的最后一次核对。抬头、确认、点头、收手仍在原来的 84 拍内。
        else if (activity == Working && age == FocusLength - Hz - ReviewTicks &&
                 !Attentive && displeasure == 0 && moodRandom.Next(2) == 0)
            reaction = new(Nod, 0);
    }

    private int PassageDelay() => moodRandom.Next(3 * 60 * Hz, 7 * 60 * Hz);

    private void ReactToTap(float x)
    {
        if (step < quietUntil || unfold != default && !LoweringHand || Interrupted) return;
        recentTaps = step - lastTap <= Hz ? recentTaps + 1 : 1;
        lastTap = step;
        if (Warning)
        {
            // 警告后还追点两次才升级。已经摇头或正在收势时不续时、不回放。
            if (recentTaps >= 2 && reaction.Tick <= Accent && reaction.Shake == 0)
            {
                insist = true;
                displeasure = 1;
            }
            return;
        }
        if (recentTaps == 1)
        {
            Acknowledge(x);
            return;
        }
        if (recentTaps == 2)
        {
            displeasure = MathF.Max(displeasure, .16f);
            reaction = default;
            return;
        }

        var kind = activity switch
        {
            Idle or Looking => Fold,
            Walking => LookBack,
            Reading when age >= Hz && age < FocusLength - Hz => Bookmark,
            Working when age >= Hz && age <= FocusLength - Hz - ReviewTicks + 38 => HandsOff,
            _ => None
        };
        if (kind == None) return;
        gripExit = null;
        recentTaps = 0;
        displeasure = MathF.Max(displeasure, .55f);
        lookUntil = step;
        dwell = DwellTicks; // 这次留在身上的指针不再覆盖看回书页、屏幕的目光。
        reaction = new(kind, -1, x < feet.X ? -1 : 1);
        if (kind == LookBack) RequestStop();
        else TryPause();
    }

    private void TryPause()
    {
        if (LoweringHand) return;
        var hand = SampleDesk(activity, age);
        // 仍走原来的相位，最长等一键。翻页在夹角、过脊、落页各留可负重的停点。
        if (reaction.Kind == Bookmark && hand.Motion is DeskMotion.TurnPage or DeskMotion.CloseBook &&
            hand.Tick is not (0 or 24 or 44 or 64 or 84 or 104)) return;
        if (reaction.Kind == HandsOff && !(hand.Motion == DeskMotion.Type && hand.Tick % 24 == 0 ||
            hand.Motion == DeskMotion.Review && hand.Tick is 0 or 38)) return;
        if (hand.Motion == DeskMotion.Release) { CancelReaction(); return; }
        reaction = reaction with { Tick = 0 };
    }

    // 不改变下层活动的实现。手已停好才冻结其年龄；只有回望的收脚、起步仍需继续走。
    private int Accent => reaction.Kind switch { Fold => 100, Bookmark => 66, HandsOff => 80, _ => 58 };

    private bool PauseForReaction()
    {
        if (!Warning) return false;
        if (reaction.Tick < 0)
        {
            if (reaction.Kind == LookBack) return false;
            TryPause();
            return reaction.Tick == 0 && Warning;
        }
        if (insist && reaction.Tick == Accent && reaction.Shake < ShakeTicks)
        {
            reaction = reaction with { Shake = reaction.Shake + 1 };
            return true;
        }
        reaction = reaction with { Tick = reaction.Tick + 1, Shake = 0 };
        if (reaction.Kind == LookBack) return PauseTravel();
        int length = reaction.Kind switch { Fold => 206, Bookmark => 124, _ => 188 };
        if (reaction.Tick < length) return true;
        FinishWarning();
        return false;
    }

    private void FinishWarning()
    {
        quietUntil = step + 3 * Hz; // 冷却按模拟时间算；连点也要留出继续做事的时间。
        CancelReaction();
    }

    private void CancelReaction()
    {
        reaction = default;
        insist = false;
        recentTaps = 0;
    }
}
