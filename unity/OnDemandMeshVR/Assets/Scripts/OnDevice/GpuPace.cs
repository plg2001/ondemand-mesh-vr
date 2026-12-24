using System;
using System.Threading.Tasks;
using UnityEngine;

namespace OnDevice
{
    /// <summary>
    /// How much of the decoder goes in each frame. The headset does not say how long the GPU worked (Vulkan with XR), so
    /// the frames say it: while they come on time the share grows, when one is missed it falls and stays below for some
    /// seconds. The clock is a real one: with XR Unity's own times are smoothed (23 December, Quest 2: 109 frames lost
    /// during a mesh, 8 seen in Time.unscaledDeltaTime). In ms of the Quest 2's GPU as the networks estimate them, not measured ones.
    /// </summary>
    public sealed class GpuPace
    {
        // Least: frames are lost for other reasons too (the room opening), and below it a mesh only gets slower: the Quest 2
        // held 4-5 through a whole chair without losing any
        const double Least = 3, Most = 9, Start = 4, Grow = 0.03;
        const float CeilingSeconds = 5;
        const int Window = 24;  // frames looked at together: a lost one shows, a late start of one does not

        readonly Generation _g;
        double _queued;
        static double _share = Start, _ceiling = Most;  // kept from an object to the next
        static float _ceilingUntil;
        int _frame = -1;
        static int _windowFrame;
        static double _windowStart = -1;

        public static double Share => _share;
        public static int Missed { get; private set; }  // frames, since the app started

        /// <param name="g">whose main-thread time is counted (null: the encoder)</param>
        public GpuPace(Generation g)
        {
            _g = g;
            if (g == null)
                return;
            _share = Math.Max(_share, Start);  // what the object before had to give up is not this one's
            _ceiling = Most;
            _ceilingUntil = 0;
        }

        /// <summary>After a piece: the next frame, if this one has had its share.</summary>
        public async Task AfterAsync(double cost)
        {
            _queued += cost;
            if (_queued < _share)
                return;
            _queued = 0;
            _g?.Release();
            await Task.Yield();
            _g?.Hold();
            if (Time.frameCount == _frame)
                return;
            _frame = Time.frameCount;
            var rate = Application.isMobilePlatform ? UnityEngine.XR.XRDevice.refreshRate : Application.targetFrameRate;
            if (rate <= 0)
                return;
            var lost = Lost(rate);
            if (lost > 0)
            {
                Missed += lost;
                _ceiling = Math.Max(Least, _share * 0.85);
                _ceilingUntil = Time.unscaledTime + CeilingSeconds;
                _share = Math.Max(Least, _share * 0.7);
            }
            else if (Time.unscaledTime > _ceilingUntil)
                _share = Math.Min(Most, _share + Grow);
            else
                _share = Math.Min(_ceiling, _share + Grow);
        }

        /// <summary>Frames lost since the window began, then a new window; 0 while there is nothing to say.</summary>
        static int Lost(double rate)
        {
            var now = Time.realtimeSinceStartupAsDouble;
            var frames = Time.frameCount - _windowFrame;
            var late = (now - _windowStart) * rate - frames;
            if (_windowStart >= 0 && frames <= Window && late < 0.75)
                return 0;
            var known = _windowStart >= 0 && frames <= 2 * Window;  // longer: nothing was queued meanwhile
            _windowFrame = Time.frameCount;
            _windowStart = now;
            return known && late >= 0.75 ? (int)Math.Round(late) : 0;
        }
    }
}
