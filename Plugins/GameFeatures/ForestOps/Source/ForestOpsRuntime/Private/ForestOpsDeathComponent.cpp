// LyraForest: how a forest soldier dies (see ForestOpsDeathComponent.h).

#include "ForestOpsDeathComponent.h"

#include "Animation/AnimMontage.h"
#include "Character/LyraHealthComponent.h"
#include "Components/LODSyncComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/PlayerState.h"
#include "PhysicsEngine/BodyInstance.h"
#include "PhysicsEngine/PhysicalAnimationComponent.h"

DEFINE_LOG_CATEGORY_STATIC(LogForestOpsDeath, Log, All);

UForestOpsDeathComponent::UForestOpsDeathComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = false;
	// After physics: the rest test reads this frame's body velocities.
	PrimaryComponentTick.TickGroup = TG_PostPhysics;
}

void UForestOpsDeathComponent::BeginPlay()
{
	Super::BeginPlay();

	if (ULyraHealthComponent* Health = ULyraHealthComponent::FindHealthComponent(GetOwner()))
	{
		HealthComponent = Health;
		Health->OnHealthChanged.AddDynamic(this, &ThisClass::HandleHealthChanged);
	}
}

void UForestOpsDeathComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (ULyraHealthComponent* Health = HealthComponent.Get())
	{
		Health->OnHealthChanged.RemoveDynamic(this, &ThisClass::HandleHealthChanged);
	}
	Super::EndPlay(EndPlayReason);
}

void UForestOpsDeathComponent::HandleHealthChanged(ULyraHealthComponent* InHealthComponent, float OldValue, float NewValue, AActor* Instigator)
{
	if (NewValue >= OldValue || Instigator == nullptr)
	{
		return;
	}
	// Lyra passes the instigator of the damage effect: the shooter's player state (its ability system's owner).
	const AActor* Source = Instigator;
	if (const APlayerState* PlayerState = Cast<APlayerState>(Instigator))
	{
		Source = PlayerState->GetPawn();
	}
	else if (const AController* Controller = Cast<AController>(Instigator))
	{
		Source = Controller->GetPawn();
	}
	if (Source != nullptr && Source != GetOwner())
	{
		LastDamageSourceLocation = Source->GetActorLocation();
		bHasLastDamageSource = true;
	}
}

USkeletalMeshComponent* UForestOpsDeathComponent::GetMesh() const
{
	const ACharacter* Character = Cast<ACharacter>(GetOwner());
	return Character ? Character->GetMesh() : nullptr;
}

UAnimMontage* UForestOpsDeathComponent::ChooseMontage(const TArray<UAnimMontage*>& Montages, FString& OutSide, float& OutAngle, FVector& OutAwayFromShooter) const
{
	const AActor* Owner = GetOwner();
	OutSide = TEXT("unknown");
	OutAngle = 0.f;
	OutAwayFromShooter = FVector::ZeroVector;

	TArray<UAnimMontage*> Candidates;
	if (bHasLastDamageSource && Owner)
	{
		const FVector ToShooter = (LastDamageSourceLocation - Owner->GetActorLocation()).GetSafeNormal2D();
		if (!ToShooter.IsNearlyZero())
		{
			const FVector Forward = Owner->GetActorForwardVector().GetSafeNormal2D();
			const FVector Right = Owner->GetActorRightVector().GetSafeNormal2D();
			OutAngle = FMath::RadiansToDegrees(FMath::Atan2(FVector::DotProduct(ToShooter, Right), FVector::DotProduct(ToShooter, Forward)));
			OutAwayFromShooter = -ToShooter;
			// Lyra's death animations are named after the side the hit comes from (measured: Front_ staggers
			// backwards, Back_ forwards, Left_ to the right, Right_ to the left).
			OutSide = FMath::Abs(OutAngle) <= 45.f ? TEXT("Front") : FMath::Abs(OutAngle) >= 135.f ? TEXT("Back") : OutAngle > 0.f ? TEXT("Right") : TEXT("Left");
			const FString Token = FString::Printf(TEXT("_%s_"), *OutSide);
			for (UAnimMontage* Montage : Montages)
			{
				if (Montage && Montage->GetName().Contains(Token))
				{
					Candidates.Add(Montage);
				}
			}
		}
	}
	if (Candidates.IsEmpty())
	{
		for (UAnimMontage* Montage : Montages)
		{
			if (Montage)
			{
				Candidates.Add(Montage);
			}
		}
	}
	return Candidates.IsEmpty() ? nullptr : Candidates[FMath::RandRange(0, Candidates.Num() - 1)];
}

void UForestOpsDeathComponent::StartDeath(const TArray<UAnimMontage*>& DeathMontages)
{
	ACharacter* Character = Cast<ACharacter>(GetOwner());
	USkeletalMeshComponent* Mesh = GetMesh();
	if (Phase != EPhase::Alive || Character == nullptr || Mesh == nullptr)
	{
		return;
	}

	FString Side;
	float Angle = 0.f;
	FVector Away;
	UAnimMontage* Montage = ChooseMontage(DeathMontages, Side, Angle, Away);
	if (Montage)
	{
		Character->PlayAnimMontage(Montage);
	}

	// Ragdoll from the first frame: every body collides with the ground, trees, rocks and the other bodies on the
	// way down (the animation alone carried the body 1.3 - 2.2 m through whatever stood there).
	const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
	const FVector MoveVelocity = Movement ? Movement->GetLastUpdateVelocity() : FVector::ZeroVector;
	Mesh->SetCollisionProfileName(TEXT("Ragdoll"));
	Mesh->SetAllBodiesBelowSimulatePhysics(RagdollRootBone, true, true);
	Mesh->SetAllPhysicsLinearVelocity(MoveVelocity, false);
	// The stagger pushes the upper body (spine_02 and everything above it), half of it the pelvis, not the legs: the
	// body folds over planted feet instead of being thrown (a push on every body threw the legs up).
	if (!Away.IsNearlyZero() && StaggerSpeed > 0.f)
	{
		static const FName UpperBodyRoot(TEXT("spine_02"));
		for (const FBodyInstance* Body : Mesh->Bodies)
		{
			if (Body == nullptr || !Body->IsInstanceSimulatingPhysics())
			{
				continue;
			}
			const FName Bone = Mesh->GetBoneName(Body->InstanceBoneIndex);
			const float Share = (Bone == UpperBodyRoot || Mesh->BoneIsChildOf(Bone, UpperBodyRoot)) ? 1.f : Bone == RagdollRootBone ? 0.5f : 0.f;
			if (Share > 0.f)
			{
				Mesh->SetPhysicsLinearVelocity(MoveVelocity + Away * (StaggerSpeed * Share), false, Bone);
			}
		}
	}

	// Motors in joint space toward the animated pose: the limbs move as captured, the trajectory is physics (so no
	// world-space target can drag a body into an obstacle). The ragdoll root stays free.
	if (Montage && OrientationStrength > 0.f)
	{
		Motors = NewObject<UPhysicalAnimationComponent>(Character, TEXT("ForestOpsDeathMotors"));
		Motors->RegisterComponent();
		Motors->SetSkeletalMeshComponent(Mesh);
		FPhysicalAnimationData Drive;
		Drive.bIsLocalSimulation = true;
		Drive.OrientationStrength = OrientationStrength;
		Drive.AngularVelocityStrength = AngularVelocityStrength;
		Drive.PositionStrength = 0.f;
		Drive.VelocityStrength = 0.f;
		Drive.MaxLinearForce = 0.f;
		Drive.MaxAngularForce = 0.f;
		Motors->ApplyPhysicalAnimationSettingsBelow(RagdollRootBone, Drive, false);
		Motors->SetStrengthMultiplyer(1.f);
	}

	Phase = Motors ? EPhase::Motors : EPhase::Settling;
	DeathStartTime = GetWorld()->GetTimeSeconds();
	RestSamples.Reset();
	DeathDescription = FString::Printf(TEXT("%s: hit from %s (%.0f deg), %s"), *GetNameSafe(Character), *Side, Angle, *GetNameSafe(Montage));
	SetComponentTickEnabled(true);
	UE_LOG(LogForestOpsDeath, Log, TEXT("Death of %s"), *DeathDescription);
}

void UForestOpsDeathComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	USkeletalMeshComponent* Mesh = GetMesh();
	if (Mesh == nullptr)
	{
		SetComponentTickEnabled(false);
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	const double Elapsed = Now - DeathStartTime;

	switch (Phase)
	{
	case EPhase::Motors:
	{
		const float Strength = Elapsed <= MotorHoldTime ? 1.f : FMath::Clamp(1.f - float((Elapsed - MotorHoldTime) / MotorFadeTime), 0.f, 1.f);
		if (Strength > 0.f && Motors)
		{
			Motors->SetStrengthMultiplyer(Strength);
			break;
		}
		if (Motors)
		{
			Motors->DestroyComponent();
			Motors = nullptr;
		}
		Phase = EPhase::Settling;
		RestSamples.Reset();
		break;
	}
	case EPhase::Settling:
	{
		float MaxMove = 0.f;
		if (UpdateRest(Mesh, Now, MaxMove))
		{
			BeginFreeze(*FString::Printf(TEXT("at rest, key points within %.1f cm for %.1f s"), MaxMove, RestWindow));
		}
		else if (Elapsed >= MaxRestWait)
		{
			BeginFreeze(*FString::Printf(TEXT("time limit, key points still moved %.1f cm in %.1f s"), MaxMove, RestWindow));
		}
		break;
	}
	case EPhase::Locking:
		if (--LockFramesLeft <= 0)
		{
			FinishFreeze();
		}
		break;
	default:
		SetComponentTickEnabled(false);
		break;
	}
}

bool UForestOpsDeathComponent::UpdateRest(USkeletalMeshComponent* Mesh, double Now, float& OutMaxMove)
{
	static const FName KeyPoints[] = {TEXT("pelvis"), TEXT("head"), TEXT("hand_l"), TEXT("hand_r"), TEXT("foot_l"), TEXT("foot_r")};
	FRestSample& Sample = RestSamples.AddDefaulted_GetRef();
	Sample.Time = Now;
	for (const FName& Point : KeyPoints)
	{
		Sample.Points.Add(Mesh->GetBoneLocation(Point));
	}
	// keep one sample just older than the window
	while (RestSamples.Num() > 2 && Now - RestSamples[1].Time >= RestWindow)
	{
		RestSamples.RemoveAt(0, EAllowShrinking::No);
	}
	OutMaxMove = 0.f;
	if (Now - RestSamples[0].Time < RestWindow)
	{
		OutMaxMove = TNumericLimits<float>::Max();
		return false;	// window not full yet
	}
	for (int32 Point = 0; Point < UE_ARRAY_COUNT(KeyPoints); ++Point)
	{
		FBox Box(ForceInit);
		for (const FRestSample& Past : RestSamples)
		{
			Box += Past.Points[Point];
		}
		OutMaxMove = FMath::Max(OutMaxMove, float(Box.GetSize().GetMax()));
	}
	return OutMaxMove <= RestMaxMove;
}

void UForestOpsDeathComponent::GetVisibleMeshes(TArray<USkeletalMeshComponent*>& OutMeshes) const
{
	USkeletalMeshComponent* Mesh = GetMesh();
	if (Mesh == nullptr)
	{
		return;
	}
	// The MetaHuman part (body, face, outfit, helmet) is a child actor attached under the hidden mannequin.
	TArray<USceneComponent*> Children;
	Mesh->GetChildrenComponents(true, Children);
	for (USceneComponent* Child : Children)
	{
		if (USkeletalMeshComponent* Skeletal = Cast<USkeletalMeshComponent>(Child))
		{
			OutMeshes.Add(Skeletal);
		}
	}
}

void UForestOpsDeathComponent::BeginFreeze(const TCHAR* Reason)
{
	USkeletalMeshComponent* Mesh = GetMesh();
	Mesh->PutAllRigidBodiesToSleep();

	// Lock every visible mesh at LOD 0 for one more evaluation before freezing it: a frozen mesh keeps the bones of
	// the LOD it was evaluated at, and switching later to a more detailed LOD would show stale finger / twist joints.
	TArray<USkeletalMeshComponent*> Visible;
	GetVisibleMeshes(Visible);
	TSet<AActor*> PartActors;
	for (USkeletalMeshComponent* Skeletal : Visible)
	{
		Skeletal->SetForcedLOD(1);
		PartActors.Add(Skeletal->GetOwner());
	}
	for (AActor* PartActor : PartActors)
	{
		TArray<ULODSyncComponent*> LODSyncs;
		if (PartActor)
		{
			PartActor->GetComponents(LODSyncs);
		}
		for (ULODSyncComponent* LODSync : LODSyncs)
		{
			LODSync->SetComponentTickEnabled(false);	// it would override the forced LOD
		}
	}
	Phase = EPhase::Locking;
	LockFramesLeft = 2;
	UE_LOG(LogForestOpsDeath, Log, TEXT("Corpse of %s frozen %.2f s after death (%s), %d visible meshes"),
		*DeathDescription, GetWorld()->GetTimeSeconds() - DeathStartTime, Reason, Visible.Num());
}

void UForestOpsDeathComponent::FinishFreeze()
{
	// The MetaHuman body retargets the mannequin every frame and its face / outfit / helmet follow the body: with
	// their ticks off the pose stays exactly as it is, whatever residual motion the solver still produces.
	TArray<USkeletalMeshComponent*> Visible;
	GetVisibleMeshes(Visible);
	for (USkeletalMeshComponent* Skeletal : Visible)
	{
		Skeletal->SetComponentTickEnabled(false);
	}
	Phase = EPhase::Frozen;
	SetComponentTickEnabled(false);
}
