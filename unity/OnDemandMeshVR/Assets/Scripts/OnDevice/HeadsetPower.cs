using System;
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

        /// <summary>The same hint for the GPU: true = its fastest sustained clocks.</summary>
        public static void Gpu(bool high)
        {
            if (Application.isEditor)
                return;
            var ok = XrPerformanceSettingsFeature.SetPerformanceLevelHint(PerformanceDomain.Gpu,
                high ? PerformanceLevelHint.SustainedHigh : PerformanceLevelHint.SustainedLow);
            Debug.Log($"[OnDevice] GPU clocks asked to the headset: {(high ? "high" : "normal")}{(ok ? "" : " (refused)")}");
        }

        static float _temperature = float.NaN;
        static double _nextReading;

        /// <summary>The battery's temperature in degrees, the one EdgeControl shows, read every 15 s; NaN when it cannot
        /// be known (in the editor).</summary>
        public static float Temperature()
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            if (Time.unscaledTimeAsDouble >= _nextReading)
            {
                _nextReading = Time.unscaledTimeAsDouble + 15;
                try
                {
                    _temperature = ReadTemperature();
                }
                catch (Exception e)
                {
                    _nextReading = double.PositiveInfinity;
                    Debug.LogWarning($"[OnDevice] battery temperature not readable: {e.Message}");
                }
            }
#endif
            return _temperature;
        }

#if UNITY_ANDROID && !UNITY_EDITOR
        /// <summary>The system keeps the last battery message: asking for it without a receiver returns it at once.</summary>
        static float ReadTemperature()
        {
            using var player = new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            using var activity = player.GetStatic<AndroidJavaObject>("currentActivity");
            using var filter = new AndroidJavaObject("android.content.IntentFilter", "android.intent.action.BATTERY_CHANGED");
            var method = AndroidJNIHelper.GetMethodID(activity.GetRawClass(), "registerReceiver",
                "(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;)Landroid/content/Intent;");
            var message = AndroidJNI.CallObjectMethod(activity.GetRawObject(), method,
                new[] { new jvalue { l = IntPtr.Zero }, new jvalue { l = filter.GetRawObject() } });
            if (message == IntPtr.Zero)
                return float.NaN;
            try
            {
                using var intent = new AndroidJavaObject(message);
                var tenths = intent.Call<int>("getIntExtra", "temperature", 0);
                return tenths > 0 ? tenths / 10f : float.NaN;
            }
            finally
            {
                AndroidJNI.DeleteLocalRef(message);
            }
        }
#endif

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
