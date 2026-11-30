// LyraForest: ForestOps game feature runtime module.

#include "HAL/IConsoleManager.h"
#include "Misc/CoreDelegates.h"
#include "Modules/ModuleManager.h"
#include "Scalability.h"

#if PLATFORM_MAC
#include "Framework/Application/SlateApplication.h"
#include "HAL/CriticalSection.h"
#include "HAL/PlatformTime.h"
#include "Mac/CocoaThread.h"
#include "Mac/MacSystemIncludes.h"
#include "Misc/ScopeLock.h"
#include <atomic>

DEFINE_LOG_CATEGORY_STATIC(LogForestOpsMouse, Log, All);

namespace ForestOpsMacMouse
{
	/**
	 * Mouse look on Mac with an Apple Magic Mouse (2026-11-28).
	 * - UE 5.9's default game-mode (high-precision) path, GameController's GCMouse (Slate.MacUseNewMouseControllerMovement=1),
	 *   never turned the camera with this mouse. DefaultEngine.ini therefore selects the AppKit path (=0), which does.
	 * - The AppKit path forwards each NSEvent delta truncated to whole points (FMacApplication::ProcessMouseMovedEvent)
	 *   with no remainder carried, and game mode turns mouse event coalescing off
	 *   (io.Mac.HighPrecisionDisablesMouseCoalescing=1). This code watches the same events and gives Slate the part the
	 *   engine drops, carried from event to event, so the camera receives the exact sum; ForestOps.Mac.MouseScale
	 *   scales the sum. Measured 2026-11-28: the Magic Mouse with macOS acceleration on sends whole points, so nothing
	 *   is added for it (its slowness was the mouse axis sensitivity, fixed in Config/Mac/MacInput.ini); devices with
	 *   fractional deltas still benefit, and the log line below is how the input was measured.
	 */
	static TAutoConsoleVariable<float> CVarMouseScale(
		TEXT("ForestOps.Mac.MouseScale"),
		1.0f,
		TEXT("Mac, AppKit mouse path, game (high-precision) mode: scale on mouse movement. 1 = the exact macOS deltas."),
		ECVF_Default);

	static TAutoConsoleVariable<bool> CVarMouseLog(
		TEXT("ForestOps.Mac.LogMouse"),
		true,
		TEXT("Mac, AppKit mouse path: log a summary of game-mode mouse movement every 10 seconds of input."),
		ECVF_Default);

	/** Written by the main (Cocoa) thread, read by the game thread; guarded by Lock. */
	struct FShared
	{
		double ToSendX = 0.0;     // movement Slate has not received yet (the engine's dropped part, scaled sum)
		double ToSendY = 0.0;
		double MacX = 0.0;        // statistics: absolute movement macOS reported, in points
		double MacY = 0.0;
		double EngineX = 0.0;     // statistics: absolute movement the engine itself forwarded
		double EngineY = 0.0;
		int32 Events = 0;
	};

	static FCriticalSection Lock;
	static FShared Shared;
	static std::atomic<bool> bGameMode{false};
	static std::atomic<double> Scale{1.0};
	static id Monitor = nil;
	static FDelegateHandle BeginFrameHandle;
	static double StatsStartTime = 0.0;
	static double AddedX = 0.0;   // statistics, game thread: absolute movement this code sent
	static double AddedY = 0.0;

	/** Main thread, for every mouse moved / dragged event the app receives. */
	static void OnMouseEvent(NSEvent* Event)
	{
		if (!bGameMode.load(std::memory_order_relaxed))
		{
			return;
		}
		const double DeltaX = [Event deltaX];
		const double DeltaY = [Event deltaY];
		const double EngineX = FMath::TruncToDouble(DeltaX);   // what FMacApplication::ProcessMouseMovedEvent forwards
		const double EngineY = FMath::TruncToDouble(DeltaY);
		const double K = Scale.load(std::memory_order_relaxed);

		FScopeLock ScopeLock(&Lock);
		Shared.ToSendX += DeltaX * K - EngineX;
		Shared.ToSendY += DeltaY * K - EngineY;
		Shared.MacX += FMath::Abs(DeltaX);
		Shared.MacY += FMath::Abs(DeltaY);
		Shared.EngineX += FMath::Abs(EngineX);
		Shared.EngineY += FMath::Abs(EngineY);
		++Shared.Events;
	}

	/** Game thread, start of every frame: before the frame pumps messages and hands mouse input to the viewports. */
	static void OnBeginFrame()
	{
		if (!FSlateApplication::IsInitialized())
		{
			return;
		}
		FSlateApplication& Slate = FSlateApplication::Get();
		const bool bNowGameMode = Slate.IsUsingHighPrecisionMouseMovment();
		bGameMode.store(bNowGameMode, std::memory_order_relaxed);
		Scale.store(FMath::Max(static_cast<double>(CVarMouseScale.GetValueOnGameThread()), 0.0), std::memory_order_relaxed);

		int32 SendX = 0;
		int32 SendY = 0;
		FShared Stats;
		bool bReportStats = false;
		const double Now = FPlatformTime::Seconds();
		{
			FScopeLock ScopeLock(&Lock);
			if (bNowGameMode)
			{
				SendX = static_cast<int32>(FMath::TruncToDouble(Shared.ToSendX));
				SendY = static_cast<int32>(FMath::TruncToDouble(Shared.ToSendY));
				Shared.ToSendX -= SendX;    // keep the fraction for the next frame
				Shared.ToSendY -= SendY;
			}
			else
			{
				Shared.ToSendX = 0.0;       // left game mode: nothing more to deliver
				Shared.ToSendY = 0.0;
			}

			if (Shared.Events > 0 && StatsStartTime == 0.0)
			{
				StatsStartTime = Now;
			}
			if (StatsStartTime > 0.0 && Now - StatsStartTime >= 10.0)
			{
				Stats = Shared;
				bReportStats = true;
				Shared.MacX = Shared.MacY = Shared.EngineX = Shared.EngineY = 0.0;
				Shared.Events = 0;
			}
		}

		if (SendX != 0 || SendY != 0)
		{
			Slate.OnRawMouseMove(SendX, SendY);
			AddedX += FMath::Abs(SendX);
			AddedY += FMath::Abs(SendY);
		}

		if (bReportStats)
		{
			if (CVarMouseLog.GetValueOnGameThread() && Stats.Events > 0)
			{
				UE_LOG(LogForestOpsMouse, Log,
					TEXT("Game-mode mouse, last %.0f s: %d events; macOS %.0f x %.0f pt, engine forwarded %.0f x %.0f, ForestOps added %.0f x %.0f (scale %.2f)"),
					Now - StatsStartTime, Stats.Events, Stats.MacX, Stats.MacY, Stats.EngineX, Stats.EngineY, AddedX, AddedY,
					Scale.load(std::memory_order_relaxed));
			}
			StatsStartTime = 0.0;
			AddedX = AddedY = 0.0;
		}
	}

	static void Register()
	{
		const IConsoleVariable* NewMousePath = IConsoleManager::Get().FindConsoleVariable(TEXT("Slate.MacUseNewMouseControllerMovement"));
		if (NewMousePath == nullptr || NewMousePath->GetBool())
		{
			UE_LOG(LogForestOpsMouse, Log, TEXT("Mac mouse: GCMouse path in use (Slate.MacUseNewMouseControllerMovement is not 0); ForestOps delta fix is off."));
			return;
		}
		if (Monitor == nil)
		{
			MainThreadCall(^{
				Monitor = [NSEvent addLocalMonitorForEventsMatchingMask:(NSEventMaskMouseMoved | NSEventMaskLeftMouseDragged | NSEventMaskRightMouseDragged | NSEventMaskOtherMouseDragged)
																handler:^NSEvent*(NSEvent* Event)
																{
																	OnMouseEvent(Event);
																	return Event;
																}];
			}, true);
		}
		if (!BeginFrameHandle.IsValid())
		{
			BeginFrameHandle = FCoreDelegates::OnBeginFrame.AddStatic(&OnBeginFrame);
		}
		UE_LOG(LogForestOpsMouse, Log, TEXT("Mac mouse: AppKit path; ForestOps gives back the fractional deltas the engine drops (ForestOps.Mac.MouseScale %.2f)."),
			CVarMouseScale.GetValueOnGameThread());
	}

	static void Unregister()
	{
		if (BeginFrameHandle.IsValid())
		{
			FCoreDelegates::OnBeginFrame.Remove(BeginFrameHandle);
			BeginFrameHandle.Reset();
		}
		bGameMode.store(false, std::memory_order_relaxed);
		if (Monitor != nil)
		{
			MainThreadCall(^{
				[NSEvent removeMonitor:Monitor];
				Monitor = nil;
			}, true);
		}
	}
}
#endif

namespace ForestOpsScalability
{
	/**
	 * Nanite triangle density per Foliage Quality preset (Low, Medium, High, Epic, Cinematic). The forest frame is
	 * dominated by Nanite rasterising masked leaves (NaniteVisBuffer is the costliest pass at every preset).
	 * High uses Medium's density: 3 px cost ~3.5 ms more VisBuffer on the M4 Pro for a difference that is hard to
	 * see at 1080p; Epic keeps 2 px.
	 * r.Nanite.MaxPixelsPerEdge is not an ECVF_Scalability variable, so Scalability.ini cannot set it (the engine
	 * ignores such lines): follow the scalability system from code instead.
	 */
	static const float MaxPixelsPerEdge[] = {5.f, 4.f, 4.f, 2.f, 1.f};

	static void Apply(const Scalability::FQualityLevels& Levels)
	{
		if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Nanite.MaxPixelsPerEdge")))
		{
			const int32 Level = FMath::Clamp(Levels.FoliageQuality, 0, UE_ARRAY_COUNT(MaxPixelsPerEdge) - 1);
			CVar->Set(MaxPixelsPerEdge[Level], ECVF_SetByGameSetting);
		}
	}
}

class FForestOpsRuntimeModule : public FDefaultModuleImpl
{
public:
	virtual void StartupModule() override
	{
		Handle = Scalability::OnScalabilitySettingsChanged.AddStatic(&ForestOpsScalability::Apply);
		ForestOpsScalability::Apply(Scalability::GetQualityLevels());
#if PLATFORM_MAC
		if (FSlateApplication::IsInitialized())
		{
			ForestOpsMacMouse::Register();
		}
		else
		{
			PostEngineInitHandle = FCoreDelegates::GetOnPostEngineInit().AddStatic(&ForestOpsMacMouse::Register);
		}
#endif
	}

	virtual void ShutdownModule() override
	{
		Scalability::OnScalabilitySettingsChanged.Remove(Handle);
#if PLATFORM_MAC
		FCoreDelegates::GetOnPostEngineInit().Remove(PostEngineInitHandle);
		ForestOpsMacMouse::Unregister();
#endif
	}

private:
	FDelegateHandle Handle;
	FDelegateHandle PostEngineInitHandle;
};

IMPLEMENT_MODULE(FForestOpsRuntimeModule, ForestOpsRuntime)
