using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.XR.OpenXR.Features.Extensions.PerformanceSettings;

namespace OnDevice
{
    /// <summary>
    /// Asks the headset for a fast CPU while a model runs on it. The Quest chooses its clocks by how well the app keeps its
    /// frame rate: since the model no longer holds the frames it saw an app with time to spare and went from CPU level 5 to
    /// 2, and a decoder pass from 111 to 167 ms (14 December). It is a hint (XR_EXT_performance_settings): the system still
    /// lowers the clocks when it gets hot.
    /// </summary>
    public static class HeadsetPower
    {
        static int _users;
        static bool _high;

        /// <summary>A model starts working. Every Start needs its Stop.</summary>
        public static void Start()
        {
            _users++;
            if (!_high)
                Set(true);
        }

        /// <summary>It has finished: back to the normal clocks, unless something else starts within two seconds.</summary>
        public static async void Stop()
        {
            _users--;
            await Task.Delay(2000);
            if (_users == 0 && _high)
                Set(false);
        }

        static void Set(bool high)
        {
            _high = high;
            if (Application.isEditor)
                return;
            var ok = XrPerformanceSettingsFeature.SetPerformanceLevelHint(PerformanceDomain.Cpu,
                high ? PerformanceLevelHint.SustainedHigh : PerformanceLevelHint.SustainedLow);
            Debug.Log($"[OnDevice] CPU clocks asked to the headset: {(high ? "high" : "normal")}{(ok ? "" : " (refused)")}");
        }
    }
}
