// LyraForest extension (not part of Epic's Lyra sample).

#include "Player/LyraForestBotController.h"

#include "Abilities/GameplayAbility.h"
#include "AbilitySystemBlueprintLibrary.h"
#include "AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "AISystem.h"
#include "Character/LyraHealthComponent.h"
#include "Engine/World.h"
#include "Equipment/LyraQuickBarComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Navigation/CrowdFollowingComponent.h"
#include "NativeGameplayTags.h"
#include "Perception/AIPerceptionComponent.h"
#include "TimerManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LyraForestBotController)

// Asset tag of every Lyra weapon fire ability (GA_Weapon_Fire and its children). Bots trigger them through a gameplay
// event (BTS_Shoot), so owner tags in SourceBlockedTags do not apply; blocking the ability tag on the ability system
// works for every activation path (ref-counted, like any other BlockAbilitiesWithTags user).
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_WeaponFireAbility, "Ability.Type.Action.WeaponFire");

// ShooterCore tags: the gameplay events that fire the gun (as BTS_Shoot does) and select a quick bar slot (magnitude =
// slot), the tag a soldier has while reloading, and the ammo counts of a gun's inventory item.
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_Event_Fire, "InputTag.Weapon.Fire");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_Event_SelectSlot, "InputTag.Ability.Quickslot.SelectSlot");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_Reloading, "Event.Movement.Reload");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_MagazineAmmo, "Lyra.ShooterGame.Weapon.MagazineAmmo");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_LyraForest_SpareAmmo, "Lyra.ShooterGame.Weapon.SpareAmmo");

ALyraForestBotController::ALyraForestBotController(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<UCrowdFollowingComponent>(TEXT("PathFollowingComponent")))
{
	// Slots as in B_Hero_Forest's InitialInventoryItems: 0 AR4, 1 KA-74U, 2 KA-Val. The values come from measured
	// matches (DEV_LOG section 21): most fights are at 45-50 m, where the bots' sight ends.
	FLyraForestBotGun& Carbine = Guns.AddDefaulted_GetRef();
	Carbine.Slot = 1;
	Carbine.FollowUpShotChance = 0.5f;

	FLyraForestBotGun& Rifle = Guns.AddDefaulted_GetRef();
	Rifle.Slot = 0;
	Rifle.MinDistance = 1500.0f;

	FLyraForestBotGun& Marksman = Guns.AddDefaulted_GetRef();
	Marksman.Slot = 2;
	Marksman.MinDistance = 5000.0f;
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

bool ALyraForestBotController::IsPawnAlive() const
{
	const ULyraHealthComponent* Health = ULyraHealthComponent::FindHealthComponent(GetPawn());
	return Health && !Health->IsDeadOrDying();
}

int32 ALyraForestBotController::FindGunForDistance(float Distance, int32 InHand) const
{
	int32 Best = 0;
	for (int32 Index = 1; Index < Guns.Num(); ++Index)
	{
		// the gun in hand keeps its range GunRangeMargin longer: a longer-range gun starts later, its own range ends later
		const float Margin = (Index > InHand) ? GunRangeMargin : -GunRangeMargin;
		if (Distance >= Guns[Index].MinDistance * GunDistanceScale + Margin)
		{
			Best = Index;
		}
	}
	return Best;
}

void ALyraForestBotController::UpdateGun()
{
	APawn* const MyPawn = GetPawn();
	const ULyraQuickBarComponent* QuickBar = FindComponentByClass<ULyraQuickBarComponent>();
	UAbilitySystemComponent* AbilitySystem = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(MyPawn);
	if (!QuickBar || !AbilitySystem || Guns.IsEmpty() || !IsPawnAlive())
	{
		return;
	}
	if (GunAbilitySystem.Get() != AbilitySystem)
	{
		if (UAbilitySystemComponent* Previous = GunAbilitySystem.Get())
		{
			Previous->AbilityActivatedCallbacks.RemoveAll(this);
		}
		AbilitySystem->AbilityActivatedCallbacks.AddUObject(this, &ThisClass::HandleAbilityActivated);
		GunAbilitySystem = AbilitySystem;
	}

	const TArray<ULyraInventoryItemInstance*> Items = QuickBar->GetSlots();
	const int32 Slot = QuickBar->GetActiveSlotIndex();
	GunInHand = Guns.IndexOfByPredicate([Slot](const FLyraForestBotGun& Gun) { return Gun.Slot == Slot; });
	if (!Items.IsValidIndex(Slot) || !Items[Slot])
	{
		return;	// no gun in hand yet (just spawned)
	}
	const auto GetAmmo = [&Items](int32 InSlot, const FGameplayTag& Tag)
	{
		return (Items.IsValidIndex(InSlot) && Items[InSlot]) ? Items[InSlot]->GetStatTagStackCount(Tag) : 0;
	};
	const auto NeedsReload = [&GetAmmo](int32 InSlot)
	{
		return GetAmmo(InSlot, TAG_LyraForest_MagazineAmmo) == 0 && GetAmmo(InSlot, TAG_LyraForest_SpareAmmo) > 0;
	};

	const double Now = GetWorld()->GetTimeSeconds();
	int32 WantedSlot = Slot;
	bool bUrgent = false;
	if (const APawn* Enemy = Cast<APawn>(GetFocusActor()))
	{
		LastEnemyTime = Now;
		const int32 Gun = FindGunForDistance(FVector::Dist(MyPawn->GetActorLocation(), Enemy->GetActorLocation()), GunInHand);
		if (GetAmmo(Guns[Gun].Slot, TAG_LyraForest_MagazineAmmo) > 0)
		{
			WantedSlot = Guns[Gun].Slot;
			bUrgent = (Gun == 0);
		}
	}
	else if (Now - LastEnemyTime >= CalmDelay)
	{
		WantedSlot = CalmSlot;
		for (int32 Other = 0; Other < Items.Num(); ++Other)
		{
			if (NeedsReload(Other))
			{
				WantedSlot = Other;	// in hand, GA_Weapon_AutoReload reloads it
				break;
			}
		}
	}

	if (WantedSlot == Slot || !Items.IsValidIndex(WantedSlot) || !Items[WantedSlot])
	{
		return;
	}
	const bool bReloading = AbilitySystem->HasMatchingGameplayTag(TAG_LyraForest_Reloading) || NeedsReload(Slot);
	if (bUrgent || (!bReloading && Now - LastGunChangeTime >= MinGunChangeInterval))
	{
		LastGunChangeTime = Now;
		FGameplayEventData Payload;
		Payload.EventMagnitude = static_cast<float>(WantedSlot);
		UAbilitySystemBlueprintLibrary::SendGameplayEventToActor(MyPawn, TAG_LyraForest_Event_SelectSlot, Payload);
	}
}

void ALyraForestBotController::HandleAbilityActivated(UGameplayAbility* Ability)
{
	const float Chance = Guns.IsValidIndex(GunInHand) ? Guns[GunInHand].FollowUpShotChance : 0.0f;
	const bool bShot = Ability && Ability->GetAssetTags().HasTag(TAG_LyraForest_WeaponFireAbility);
	if (bShot && Chance > 0.0f && FMath::FRand() < Chance)
	{
		GetWorldTimerManager().SetTimer(FollowUpShotTimer, this, &ThisClass::FireFollowUpShot, FollowUpShotDelay);
	}
}

void ALyraForestBotController::FireFollowUpShot()
{
	// Lyra's fire abilities can still be activated while their owner is dying
	if (Cast<APawn>(GetFocusActor()) && IsPawnAlive())
	{
		UAbilitySystemBlueprintLibrary::SendGameplayEventToActor(GetPawn(), TAG_LyraForest_Event_Fire, FGameplayEventData());
	}
}

void ALyraForestBotController::OnUnPossess()
{
	SetHoldFire(false);
	GetWorldTimerManager().ClearTimer(GunTimer);
	GetWorldTimerManager().ClearTimer(FollowUpShotTimer);
	GunInHand = INDEX_NONE;
	Super::OnUnPossess();
}

void ALyraForestBotController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);

	// The perception component outlives the pawn. Without this, a soldier who has just respawned at the base can still
	// have an enemy that the last one saw as its target (measured: up to 270 m away, for up to 2 s), and takes out the
	// long-range gun for it.
	if (UAIPerceptionComponent* Perception = GetPerceptionComponent())
	{
		Perception->ForgetAll();
	}

	AimNoiseSeed = FMath::FRandRange(0.0f, 1000.0f);
	AimTarget.Reset();

	GunDistanceScale = FMath::FRandRange(1.0f - GunDistanceVariation, 1.0f + GunDistanceVariation);
	LastEnemyTime = GetWorld()->GetTimeSeconds();
	LastGunChangeTime = LastEnemyTime - MinGunChangeInterval;
	GetWorldTimerManager().SetTimer(GunTimer, this, &ThisClass::UpdateGun, GunUpdateInterval, /*bLoop=*/ true,
		FMath::FRandRange(0.0f, GunUpdateInterval));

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
