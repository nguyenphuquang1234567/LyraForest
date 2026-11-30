// LyraForest: parent class of the soldier body's anim BP (runtime IK retargeting from Lyra's hidden mannequin).

#pragma once

#include "Animation/AnimInstance.h"

#include "ForestOpsBodyAnimInstance.generated.h"

class USkeletalMeshComponent;

/**
 * Parent class of ABP_ForestSoldierBody, the anim BP of the MetaHuman body of a Lyra character part. Its anim graph is a
 * single Retarget Pose From Mesh node running the IK Retargeter RTG_LyraToForestSoldier: every frame it retargets the
 * pose of Lyra's hidden animation mannequin (the first skeletal mesh up the attachment chain) onto the body.
 *
 * This class only makes sure every mesh reads a pose that is final for the frame:
 *  - the body evaluates after the mannequin, and after physics: a dead soldier's mannequin is a ragdoll whose bones
 *    physics writes at the end of the physics step (reading earlier alternated between its animated and its simulated
 *    pose from frame to frame - dead soldiers twitched);
 *  - the meshes attached under the body (MetaHuman face, outfit, helmet) evaluate after the body;
 *  - meshes following the body through leader pose get their own UForestOpsFollowPoseAnimInstance (a copy of the
 *    body's pose) instead: a leader only evaluates the bones its own LODs need, and a body hidden under gloves does not
 *    need the hand corrective joints the gloves are skinned to (leader pose leaves those at the origin: stretched
 *    gloves);
 *  - the local player's own soldier stays at LOD 0 (bLocalPlayerAtFullDetail).
 */
UCLASS(Transient, Blueprintable, BlueprintType, meta = (DisplayName = "ForestOps Body Anim Instance"))
class UForestOpsBodyAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:

	/** Give meshes that follow this one through leader pose (MetaHuman outfit pieces) their own copy of its pose. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Body")
	bool bDriveLeaderPoseFollowers = true;

	/**
	 * Keep the local player's own soldier at LOD 0 (through the part's MetaHuman LOD Sync component). It is always about
	 * 3 m in front of the shoulder camera, but the Low and Medium presets bias skeletal meshes down 2 / 1 LODs
	 * (r.SkeletalMeshLODBias): the body then drops its finger and corrective joints and the low-poly gloves let the
	 * body's hands show through. Other soldiers keep the preset's LODs.
	 */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Body")
	bool bLocalPlayerAtFullDetail = true;

	/** The mesh the pose is retargeted from: the first skeletal mesh up the attachment chain (Lyra's mannequin). */
	UFUNCTION(BlueprintPure, Category = "Body")
	USkeletalMeshComponent* GetSourceMesh() const { return SourceMesh.Get(); }

protected:

	virtual void NativeInitializeAnimation() override;
	virtual void NativeBeginPlay() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

private:

	/** Evaluate after the source mesh and after physics. Returns true when the source changed. */
	bool UpdateSource();

	/** Meshes attached under this one evaluate after it; leader-pose followers get their own pose copy. */
	void UpdateAttachedMeshes();

	/** bLocalPlayerAtFullDetail: force or release LOD 0 when the soldier becomes / stops being the local player's. */
	void UpdateLocalPlayerDetail();

	TWeakObjectPtr<USkeletalMeshComponent> SourceMesh;
	bool bFullDetailApplied = false;
	TArray<TWeakObjectPtr<USkeletalMeshComponent>, TInlineAllocator<8>> OrderedMeshes;

	/** Lyra attaches the part after it spawned, construction scripts may attach followers after BeginPlay. */
	int32 AttachedMeshChecksLeft = 30;
};
