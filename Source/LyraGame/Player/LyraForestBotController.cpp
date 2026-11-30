// LyraForest extension (not part of Epic's Lyra sample).

#include "Player/LyraForestBotController.h"

#include "AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "AISystem.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Navigation/CrowdFollowingComponent.h"
#include "NativeGameplayTags.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LyraForestBotController)

// Asset tag of every Lyra weapon fire ability (GA_Weapon_Fire and its children). Bots trigger them through a gameplay
// event (BTS_Shoot), so owner tags in SourceBlockedTags do not apply; blocking the ability tag on the ability system
// works for every activation path (ref-counted, like any other BlockAbilitiesWithTags user).
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_WeaponFireAbility, "Ability.Type.Action.WeaponFire");

ALyraForestBotController::ALyraForestBotController(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<UCrowdFollowingComponent>(TEXT("PathFollowingComponent")))
{
}

void ALyraForestBotController::UpdateControlRotation(float DeltaTime, bool bUpdatePawn)
{
	APawn* const MyPawn = GetPawn();
	const FVector FocalPoint = GetFocalPoint();
	if (!MyPawn || !FAISystem::IsValidLocation(FocalPoint))
	{
		// no focus (moving along a path): same as AAIController, the view follows the pawn's orientation
		AimTarget.Reset();
		CurrentAimError = 0.0f;
		SetHoldFire(false);
		Super::UpdateControlRotation(DeltaTime, bUpdatePawn);
		return;
	}

	const FVector ViewLocation = MyPawn->GetPawnViewLocation();
	FRotator Desired = (FocalPoint - ViewLocation).Rotation();
	const APawn* FocusPawn = Cast<APawn>(GetFocusActor());
	if (!FocusPawn)
	{
		// as AAIController: only pitch the view when looking at another pawn
		Desired.Pitch = 0.0f;
		AimTarget.Reset();
		CurrentAimError = 0.0f;
	}
	else
	{
		if (AimTarget.Get() != FocusPawn)
		{
			AimTarget = FocusPawn;
			AimTrackTime = 0.0f;
		}
		AimTrackTime += DeltaTime;
		const float Settle = FMath::Clamp(AimTrackTime / FMath::Max(AimSettleTime, 0.01f), 0.0f, 1.0f);
		float Error = FMath::Lerp(AcquireAimError, SettledAimError, Settle * (2.0f - Settle));

		const float OwnSpeed = MyPawn->GetVelocity().Size2D();
		Error += MovingAimError * FMath::Clamp(OwnSpeed / FMath::Max(RunSpeedReference, 1.0f), 0.0f, 1.0f);

		const FVector LineOfSight = (FocalPoint - ViewLocation).GetSafeNormal();
		const FVector TargetVelocity = FocusPawn->GetVelocity();
		const float CrossingSpeed = (TargetVelocity - LineOfSight * FVector::DotProduct(TargetVelocity, LineOfSight)).Size();
		Error += CrossingAimError * FMath::Clamp(CrossingSpeed / FMath::Max(CrossingSpeedReference, 1.0f), 0.0f, 1.5f);

		// smooth wander around the target (two decorrelated noise channels, vertical error smaller)
		AimNoiseTime += DeltaTime * AimWanderFrequency;
		Desired.Yaw += Error * FMath::PerlinNoise1D(AimNoiseTime + AimNoiseSeed);
		Desired.Pitch += 0.6f * Error * FMath::PerlinNoise1D(1.37f * AimNoiseTime + AimNoiseSeed + 57.31f);
		CurrentAimError = Error;
	}

	// turn toward the aim point like a stick / mouse: exponential approach with a capped turn rate
	const FRotator Current = GetControlRotation();
	FRotator Step = (FMath::RInterpTo(Current, Desired, DeltaTime, TurnInterpSpeed) - Current).GetNormalized();
	const float MaxStep = MaxTurnRate * DeltaTime;
	Step.Yaw = FMath::Clamp(Step.Yaw, -MaxStep, MaxStep);
	Step.Pitch = FMath::Clamp(Step.Pitch, -MaxStep, MaxStep);
	FRotator NewControlRotation = (Current + Step).GetNormalized();
	NewControlRotation.Roll = 0.0f;
	SetControlRotation(NewControlRotation);

	if (bUpdatePawn && !MyPawn->GetActorRotation().Equals(NewControlRotation, 1e-3f))
	{
		MyPawn->FaceRotation(NewControlRotation, DeltaTime);
	}

	// hold fire until the view has come round onto the enemy (the aim error itself stays inside this cone)
	bool bHold = false;
	if (FocusPawn)
	{
		const FVector ToTarget = (FocalPoint - ViewLocation).GetSafeNormal();
		const float CosOff = FVector::DotProduct(NewControlRotation.Vector(), ToTarget);
		bHold = CosOff < FMath::Cos(FMath::DegreesToRadians(HoldFireAngle));
	}
	SetHoldFire(bHold);
}

void ALyraForestBotController::SetHoldFire(bool bHold)
{
	const FGameplayTagContainer FireAbilityTags(TAG_LyraForest_WeaponFireAbility);
	UAbilitySystemComponent* AbilitySystem = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(GetPawn());
	if (bHoldingFire && HoldFireAbilitySystem.Get() != AbilitySystem)
	{
		// the ability system lives on the player state; release the block where it was added
		if (UAbilitySystemComponent* Previous = HoldFireAbilitySystem.Get())
		{
			Previous->UnBlockAbilitiesWithTags(FireAbilityTags);
		}
		bHoldingFire = false;
		HoldFireAbilitySystem.Reset();
	}
	if (bHold == bHoldingFire || !AbilitySystem)
	{
		return;
	}
	if (bHold)
	{
		AbilitySystem->BlockAbilitiesWithTags(FireAbilityTags);
		HoldFireAbilitySystem = AbilitySystem;
	}
	else
	{
		AbilitySystem->UnBlockAbilitiesWithTags(FireAbilityTags);
		HoldFireAbilitySystem.Reset();
	}
	bHoldingFire = bHold;
}

void ALyraForestBotController::OnUnPossess()
{
	SetHoldFire(false);
	Super::OnUnPossess();
}

void ALyraForestBotController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	AimNoiseSeed = FMath::FRandRange(0.0f, 1000.0f);
	AimTarget.Reset();

	if (const ACharacter* Character = Cast<ACharacter>(InPawn))
	{
		if (UCharacterMovementComponent* Movement = Character->GetCharacterMovement())
		{
			if (FNavMovementProperties* NavProps = Movement->GetNavMovementProperties())
			{
				NavProps->bUseAccelerationForPaths = true;
			}
		}
	}

	if (UCrowdFollowingComponent* Crowd = Cast<UCrowdFollowingComponent>(GetPathFollowingComponent()))
	{
		Crowd->SetCrowdSeparation(true);
		Crowd->SetCrowdSeparationWeight(CrowdSeparationWeight);
		Crowd->SetCrowdCollisionQueryRange(CrowdCollisionQueryRange);
		Crowd->SetCrowdAvoidanceQuality(ECrowdAvoidanceQuality::High);
	}
}
