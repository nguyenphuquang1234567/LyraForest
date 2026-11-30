// LyraForest: drives a cosmetic MetaHuman body from Lyra's hidden animation mannequin.

#pragma once

#include "Animation/AnimInstance.h"

#include "ForestOpsFollowPoseAnimInstance.generated.h"

/**
 * Copies the pose of the first skeletal mesh up the attachment chain. The soldier's MetaHuman body is retargeted from
 * Lyra's mannequin by the IK Retargeter (ABP_ForestSoldierBody, UForestOpsBodyAnimInstance); this class drives the
 * outfit and helmet meshes from that body (UForestOpsBodyAnimInstance hands it to the body's leader-pose followers).
 * It can still follow a mesh with another skeleton, the way it drove the body before the IK Retargeter took over.
 * Unlike Copy Pose From Mesh it keeps the part's own bone lengths:
 *  - every bone that exists in both skeletons copies the mannequin's local rotation (UE5 mannequin and MetaHuman share
 *    joint names and orientations), translations stay those of the part's reference pose;
 *  - root and pelvis are placed where the mannequin's are, in world space (so a part scaled to the mannequin's height
 *    moves exactly with the capsule);
 *  - arms and legs are solved with two-bone IK onto the mannequin's hands and feet (elbows / knees use the mannequin's
 *    as pole targets), so weapons attached to the mannequin's hand and Lyra's left-hand IK stay in the visible hands.
 * Bones only the part has (MetaHuman correctives, twist helpers...) keep their reference pose relative to their parent
 * and are left to the part's post-process anim BP. The source is the first skeletal mesh up the attachment chain.
 */
UCLASS(Transient, Blueprintable, BlueprintType, meta = (DisplayName = "ForestOps Follow Pose Anim Instance"))
class UForestOpsFollowPoseAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:

	/** Solve both arms onto the mannequin's hands (keeps weapons in the visible hands). */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Follow Pose")
	bool bArmIK = true;

	/** Solve both legs onto the mannequin's feet (no foot sliding when proportions differ). */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Follow Pose")
	bool bLegIK = true;

	/**
	 * Meshes following this one through leader pose (MetaHuman clothing) get their own follow-pose instance instead:
	 * a leader only evaluates the bones its own LODs need, and a MetaHuman body hidden under gloves does not need the
	 * hand corrective joints the gloves are skinned to (leader pose leaves them at the origin - stretched gloves).
	 */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Follow Pose")
	bool bDriveLeaderPoseFollowers = true;

protected:

	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;
	virtual void NativeBeginPlay() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

private:

	void TakeOverLeaderPoseFollowers();

	int32 FollowerChecksLeft = 30;
};
