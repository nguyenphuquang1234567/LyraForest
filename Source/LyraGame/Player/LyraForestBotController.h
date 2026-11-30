// LyraForest extension (not part of Epic's Lyra sample).

#pragma once

#include "Player/LyraPlayerBotController.h"

#include "LyraForestBotController.generated.h"

/**
 * ALyraForestBotController
 *
 *	Lyra's player-bot controller for large outdoor maps. Same perception, team handling and respawn as Lyra's; differs in:
 *	  - path following uses UCrowdFollowingComponent (detour crowd avoidance: bots steer around each other and
 *	    around tight gaps between trunks instead of pushing into them);
 *	  - the possessed character follows paths through acceleration (bUseAccelerationForPaths), so starts, stops and
 *	    turns come from CharacterMovement acceleration/braking exactly like a player's input. Lyra's animation
 *	    (start/stop/pivot states, distance matching, stride warping) keys off acceleration; with the engine default
 *	    (velocity set directly) bots snap to full speed and the locomotion graph skips those states;
 *	  - human-like aim. AAIController puts the control rotation exactly on the focal point every frame, and Lyra's
 *	    weapon traces follow the control rotation, so a stock bot turns and hits perfectly the frame it sees someone.
 *	    Here the view turns toward the focus at a limited rate, and while the focus is a pawn an angular aim error
 *	    wanders around the target: large when the target is (re)acquired, settling while the bot keeps tracking it,
 *	    larger while the bot runs or the target crosses its view fast. Lyra's BTS_Shoot fires whenever the target is
 *	    set, even while the bot is still turning; while the view is more than HoldFireAngle off the target the
 *	    controller blocks the fire abilities (asset tag Ability.Type.Action.WeaponFire) on the bot's ability system.
 *	Lives in LyraGame because ALyraPlayerBotController is not exported to other modules.
 */
UCLASS(Blueprintable)
class ALyraForestBotController : public ALyraPlayerBotController
{
	GENERATED_BODY()

public:

	ALyraForestBotController(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

protected:

	virtual void OnPossess(APawn* InPawn) override;
	virtual void OnUnPossess() override;
	virtual void UpdateControlRotation(float DeltaTime, bool bUpdatePawn = true) override;

	// Fire is held while the view points more than this many degrees away from the focused enemy.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float HoldFireAngle = 7.0f;

	// Upper limit of the view's turn rate, degrees per second.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float MaxTurnRate = 420.0f;

	// Exponential approach speed of the view toward the aim point (higher = snappier).
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float TurnInterpSpeed = 10.0f;

	// Aim error (degrees) right after a new target is acquired.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float AcquireAimError = 4.5f;

	// Aim error (degrees) after tracking the same target for AimSettleTime.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float SettledAimError = 0.6f;

	// Seconds of continuous tracking until the aim error has settled.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float AimSettleTime = 1.4f;

	// Extra aim error (degrees) while the bot itself moves at RunSpeedReference.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float MovingAimError = 1.2f;

	// Extra aim error (degrees) for a target crossing the line of sight at CrossingSpeedReference.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float CrossingAimError = 1.5f;

	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float RunSpeedReference = 600.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float CrossingSpeedReference = 400.0f;

	// How fast the aim error wanders around the target (noise cycles per second).
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Aim")
	float AimWanderFrequency = 0.8f;

	// Separation weight of the detour crowd (higher keeps bots further apart).
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Movement")
	float CrowdSeparationWeight = 3.0f;

	// Collision query range of the detour crowd agent, in cm.
	UPROPERTY(EditDefaultsOnly, Category = "Forest|Movement")
	float CrowdCollisionQueryRange = 600.0f;

public:

	// Current angular aim error in degrees (0 when not focusing a pawn); for debugging and tests.
	UFUNCTION(BlueprintPure, Category = "Forest|Aim")
	float GetCurrentAimError() const { return CurrentAimError; }

	// True while fire is held because the view is still turning onto the target.
	UFUNCTION(BlueprintPure, Category = "Forest|Aim")
	bool IsHoldingFire() const { return bHoldingFire; }

private:

	void SetHoldFire(bool bHold);

	TWeakObjectPtr<class UAbilitySystemComponent> HoldFireAbilitySystem;
	bool bHoldingFire = false;
	TWeakObjectPtr<const AActor> AimTarget;
	float AimTrackTime = 0.0f;
	float AimNoiseTime = 0.0f;
	float AimNoiseSeed = 0.0f;
	float CurrentAimError = 0.0f;
};
