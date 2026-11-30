// LyraForest: how a forest soldier dies - a death animation that matches the direction of the killing shot, played
// through an active ragdoll, then a corpse that comes to rest and stays still.

#pragma once

#include "Components/ActorComponent.h"

#include "ForestOpsDeathComponent.generated.h"

class UAnimMontage;
class ULyraHealthComponent;
class UPhysicalAnimationComponent;
class USkeletalMeshComponent;

/**
 * Death of a soldier (2026-11-28; user: "is there a death that looks professional", "the body clips when it dies",
 * "dead bodies still twitch"). Lyra's own flow (B_Hero_Default) picked one of its six death animations at random,
 * whatever the direction of the shot, and turned the mannequin into a ragdoll 0.1 - 0.6 s later. The animations are
 * about 1 s long and push the body 1.3 - 2.2 m while the head drops from 159 to 74 - 121 cm (a stagger meant to end in
 * a ragdoll); played without collision they carried bodies into trees, rocks and slopes, and the ragdoll then started
 * inside them.
 *
 * StartDeath (called from B_Hero_Forest's PlayDeathMontage override):
 *  1. picks the animation of the side the killing damage came from (Lyra names them AM_MM_Death_Front_ / Back_ /
 *     Left_ / Right_: hit from the front staggers backwards, from the left to the right, ...);
 *  2. turns the mannequin into a ragdoll at once - every body collides with the world and with the other bodies from
 *     the first frame - with physical-animation motors in joint space pulling each body toward the animated pose
 *     (knees buckle, arms swing as in the capture), and a push away from the shooter (the animation's stagger);
 *  3. fades the motors out (a limp body lands), waits until the corpse stays still (pelvis, head, hands and feet
 *     within 4 cm for 0.4 s; 3 s at most), puts the bodies to sleep and then freezes the pose of every visible mesh of
 *     the soldier (MetaHuman body, face, outfit, helmet) at LOD 0: the MetaHuman retargets the mannequin every frame,
 *     so any residual solver motion showed as twitching (measured: a lying ragdoll keeps moving its light bodies by a
 *     few millimetres per frame, up to a few centimetres, for as long as Lyra keeps the corpse).
 *
 * No blood (2026-11-29, user: "remove the blood, delete the whole blood pack"): the pool that used to be spawned under
 * the corpse's chest came from the Vefects blood pack, which is no longer in the project.
 *
 * The killing direction comes from the last damage this pawn took (ULyraHealthComponent::OnHealthChanged instigator:
 * Lyra passes the shooter's player state). Without one (fall, self damage, a client without the instigator) a random
 * animation plays, as before.
 */
UCLASS(ClassGroup = (ForestOps), meta = (BlueprintSpawnableComponent))
class FORESTOPSRUNTIME_API UForestOpsDeathComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UForestOpsDeathComponent();

	/** Plays the death that matches the killing shot and starts the active ragdoll (see the class comment). */
	UFUNCTION(BlueprintCallable, Category = "ForestOps|Death")
	void StartDeath(const TArray<UAnimMontage*>& DeathMontages);

	/** True once StartDeath ran. */
	UFUNCTION(BlueprintPure, Category = "ForestOps|Death")
	bool HasStartedDeath() const { return Phase != EPhase::Alive; }

	/** The body that becomes the ragdoll together with everything below it. */
	UPROPERTY(EditAnywhere, Category = "Death")
	FName RagdollRootBone = TEXT("pelvis");

	/** Seconds the motors hold the animated pose at full strength. */
	UPROPERTY(EditAnywhere, Category = "Death|Motors", meta = (ClampMin = 0))
	float MotorHoldTime = 0.6f;

	/** Seconds over which the motors then fade out to a limp body. */
	UPROPERTY(EditAnywhere, Category = "Death|Motors", meta = (ClampMin = 0.05))
	float MotorFadeTime = 0.5f;

	/** Joint-space orientation drive toward the animated pose (physical animation, acceleration units). */
	UPROPERTY(EditAnywhere, Category = "Death|Motors", meta = (ClampMin = 0))
	float OrientationStrength = 2000.f;

	/** Joint-space angular velocity drive (damping of the pose drive). */
	UPROPERTY(EditAnywhere, Category = "Death|Motors", meta = (ClampMin = 0))
	float AngularVelocityStrength = 150.f;

	/**
	 * Speed (cm/s) given to the upper body (bodies from spine_02 up) away from the shooter, half of it to the pelvis,
	 * none to the legs: the body folds and collapses with the animation's stagger instead of being thrown (a push on
	 * the whole body threw the legs up).
	 */
	UPROPERTY(EditAnywhere, Category = "Death|Motors", meta = (ClampMin = 0))
	float StaggerSpeed = 120.f;

	/**
	 * The corpse is at rest when none of its key points (pelvis, head, hands, feet) left a box of this size (cm) during
	 * the last RestWindow seconds. Measured on positions, not velocities: a lying ragdoll keeps a solver jitter of a few
	 * millimetres per frame (100 - 250 deg/s on light bodies) that a velocity test never lets through.
	 */
	UPROPERTY(EditAnywhere, Category = "Death|Rest", meta = (ClampMin = 0))
	float RestMaxMove = 4.f;

	UPROPERTY(EditAnywhere, Category = "Death|Rest", meta = (ClampMin = 0.05))
	float RestWindow = 0.4f;

	/** Seconds after the death started after which the corpse is frozen even if it still moves (Lyra removes it ~4.2 s). */
	UPROPERTY(EditAnywhere, Category = "Death|Rest", meta = (ClampMin = 0.5))
	float MaxRestWait = 3.f;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	enum class EPhase : uint8
	{
		Alive,
		Motors,		// ragdoll with the pose motors (holding, then fading)
		Settling,	// limp ragdoll, waiting for rest
		Locking,	// visible meshes forced to LOD 0 for one evaluation
		Frozen,		// visible meshes no longer update
	};

	UFUNCTION()
	void HandleHealthChanged(ULyraHealthComponent* HealthComponent, float OldValue, float NewValue, AActor* Instigator);

	USkeletalMeshComponent* GetMesh() const;
	UAnimMontage* ChooseMontage(const TArray<UAnimMontage*>& Montages, FString& OutSide, float& OutAngle, FVector& OutAwayFromShooter) const;
	void BeginFreeze(const TCHAR* Reason);
	void FinishFreeze();
	void GetVisibleMeshes(TArray<USkeletalMeshComponent*>& OutMeshes) const;

	TWeakObjectPtr<ULyraHealthComponent> HealthComponent;
	FVector LastDamageSourceLocation = FVector::ZeroVector;
	bool bHasLastDamageSource = false;

	UPROPERTY(Transient)
	TObjectPtr<UPhysicalAnimationComponent> Motors;

	/** Key-point positions of the settling corpse, oldest first: time, then pelvis / head / hands / feet. */
	struct FRestSample
	{
		double Time = 0.0;
		TArray<FVector, TInlineAllocator<6>> Points;
	};
	TArray<FRestSample> RestSamples;

	/** True when the corpse stayed inside RestMaxMove for RestWindow. Records this frame's sample. */
	bool UpdateRest(USkeletalMeshComponent* Mesh, double Now, float& OutMaxMove);

	EPhase Phase = EPhase::Alive;
	double DeathStartTime = 0.0;
	int32 LockFramesLeft = 0;
	FString DeathDescription;
};
