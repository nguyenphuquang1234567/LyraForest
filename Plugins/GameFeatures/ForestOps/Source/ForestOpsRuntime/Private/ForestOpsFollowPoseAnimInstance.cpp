// LyraForest: drives a cosmetic MetaHuman body from Lyra's hidden animation mannequin.

#include "ForestOpsFollowPoseAnimInstance.h"

#include "Animation/AnimInstanceProxy.h"
#include "BonePose.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "TwoBoneIK.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsFollowPoseAnimInstance)

namespace ForestOpsFollowPose
{
	// upper / middle / end bone of each solved limb
	static const FName LimbBones[4][3] = {
		{TEXT("upperarm_l"), TEXT("lowerarm_l"), TEXT("hand_l")},
		{TEXT("upperarm_r"), TEXT("lowerarm_r"), TEXT("hand_r")},
		{TEXT("thigh_l"), TEXT("calf_l"), TEXT("foot_l")},
		{TEXT("thigh_r"), TEXT("calf_r"), TEXT("foot_r")},
	};
}

/** Game-thread snapshot of the source mannequin + the worker-thread pose evaluation. */
struct FForestOpsFollowPoseProxy : public FAnimInstanceProxy
{
	explicit FForestOpsFollowPoseProxy(UAnimInstance* InAnimInstance)
		: FAnimInstanceProxy(InAnimInstance)
	{
	}

	struct FLimb
	{
		int32 Target[3] = {INDEX_NONE, INDEX_NONE, INDEX_NONE};	// target mesh (reference skeleton) bone indices
		int32 Source[3] = {INDEX_NONE, INDEX_NONE, INDEX_NONE};	// source mesh bone indices
		bool bArm = true;
	};

	TWeakObjectPtr<USkeletalMeshComponent> SourceComponent;
	TWeakObjectPtr<const USkeletalMesh> MappedSourceMesh;
	TWeakObjectPtr<const USkeletalMesh> MappedTargetMesh;

	TArray<int32> TargetToSource;		// per target mesh bone: source bone index or INDEX_NONE
	TArray<FLimb> Limbs;
	int32 TargetRoot = INDEX_NONE, TargetPelvis = INDEX_NONE;
	int32 SourceRoot = INDEX_NONE, SourcePelvis = INDEX_NONE;

	// per source bone, refreshed every update
	TArray<FQuat> SourceLocalRotation;	// relative to its parent
	TArray<FVector> SourcePosition;		// in the target's component space
	TArray<FQuat> SourceRotation;		// in the target's component space
	TBitArray<> SourceValid;			// evaluated by the source this frame (bones outside its LOD's required set are not)

	bool bHasSource = false;
	bool bArmIK = true;
	bool bLegIK = true;
	bool bRagdoll = false;		// the source is simulating (dead soldier): copy its pose, no IK

	static USkeletalMeshComponent* FindSource(const USkeletalMeshComponent* Target)
	{
		for (USceneComponent* Parent = Target->GetAttachParent(); Parent; Parent = Parent->GetAttachParent())
		{
			if (USkeletalMeshComponent* Mesh = Cast<USkeletalMeshComponent>(Parent))
			{
				return Mesh;
			}
		}
		return nullptr;
	}

	void BuildMapping(const USkeletalMesh* SourceMesh, const USkeletalMesh* TargetMesh)
	{
		const FReferenceSkeleton& SourceRef = SourceMesh->GetRefSkeleton();
		const FReferenceSkeleton& TargetRef = TargetMesh->GetRefSkeleton();
		TargetToSource.SetNumUninitialized(TargetRef.GetNum());
		for (int32 Index = 0; Index < TargetRef.GetNum(); ++Index)
		{
			TargetToSource[Index] = SourceRef.FindBoneIndex(TargetRef.GetBoneName(Index));
		}
		TargetRoot = TargetRef.GetNum() > 0 ? 0 : INDEX_NONE;
		SourceRoot = SourceRef.GetNum() > 0 ? 0 : INDEX_NONE;
		TargetPelvis = TargetRef.FindBoneIndex(TEXT("pelvis"));
		SourcePelvis = SourceRef.FindBoneIndex(TEXT("pelvis"));

		Limbs.Reset();
		for (int32 LimbIndex = 0; LimbIndex < 4; ++LimbIndex)
		{
			FLimb Limb;
			Limb.bArm = LimbIndex < 2;
			bool bValid = true;
			for (int32 Joint = 0; Joint < 3; ++Joint)
			{
				Limb.Target[Joint] = TargetRef.FindBoneIndex(ForestOpsFollowPose::LimbBones[LimbIndex][Joint]);
				Limb.Source[Joint] = SourceRef.FindBoneIndex(ForestOpsFollowPose::LimbBones[LimbIndex][Joint]);
				bValid &= Limb.Target[Joint] != INDEX_NONE && Limb.Source[Joint] != INDEX_NONE;
			}
			if (bValid)
			{
				Limbs.Add(Limb);
			}
		}
		MappedSourceMesh = SourceMesh;
		MappedTargetMesh = TargetMesh;
	}

	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override
	{
		FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);

		bHasSource = false;
		if (const UForestOpsFollowPoseAnimInstance* Instance = Cast<UForestOpsFollowPoseAnimInstance>(InAnimInstance))
		{
			bArmIK = Instance->bArmIK;
			bLegIK = Instance->bLegIK;
		}

		USkeletalMeshComponent* Target = InAnimInstance->GetSkelMeshComponent();
		if (!Target || !Target->GetSkeletalMeshAsset())
		{
			return;
		}

		USkeletalMeshComponent* Source = SourceComponent.Get();
		if (!Source || Source->GetAttachmentRootActor() != Target->GetAttachmentRootActor())
		{
			// Lyra attaches the part actor after it spawned: look again until the mannequin shows up, then make sure
			// it animates before this mesh does
			Source = FindSource(Target);
			SourceComponent = Source;
			if (Source)
			{
				Target->AddTickPrerequisiteComponent(Source);
				// read the mannequin after physics: once it is a ragdoll, physics writes its bones at the end of the
				// physics step (EndPhysics); reading earlier alternated between its animated and its simulated pose
				// from frame to frame (dead soldiers twitched)
				Target->SetTickGroup(TG_PostPhysics);
			}
		}
		if (!Source || !Source->IsRegistered())
		{
			return;
		}
		if (USkeletalMeshComponent* Leader = Cast<USkeletalMeshComponent>(Source->LeaderPoseComponent.Get()))
		{
			Source = Leader;
		}
		const USkeletalMesh* SourceMesh = Source->GetSkeletalMeshAsset();
		if (!SourceMesh)
		{
			return;
		}
		bRagdoll = Source->IsSimulatingPhysics(TEXT("pelvis"));

		const TArray<FTransform>& SourcePose = Source->GetComponentSpaceTransforms();
		const FReferenceSkeleton& SourceRef = SourceMesh->GetRefSkeleton();
		if (SourcePose.Num() != SourceRef.GetNum())
		{
			return;
		}
		if (MappedSourceMesh.Get() != SourceMesh || MappedTargetMesh.Get() != Target->GetSkeletalMeshAsset())
		{
			BuildMapping(SourceMesh, Target->GetSkeletalMeshAsset());
		}

		// source component space -> target component space (handles a scaled part, e.g. a MetaHuman sized down to
		// the mannequin's height)
		const FTransform SourceToTarget = Source->GetComponentTransform().GetRelativeTransform(Target->GetComponentTransform());
		const FQuat SourceToTargetRotation = SourceToTarget.GetRotation();

		const int32 NumBones = SourcePose.Num();
		SourceLocalRotation.SetNumUninitialized(NumBones);
		SourcePosition.SetNumUninitialized(NumBones);
		SourceRotation.SetNumUninitialized(NumBones);

		// Only bones the source evaluated this frame: its current LOD's bones, plus always-animated socket bones. The
		// others keep whatever they held when last evaluated - the reference pose, or a pose frozen when the source
		// switched to a lower LOD - and copying those gave the outfit garbage rotations (spiky glove fingers, twisted
		// sleeves on soldiers whose MetaHuman body had dropped its finger, twist and corrective joints).
		const TArray<FBoneIndexType>& Evaluated = Source->FillComponentSpaceTransformsRequiredBones;
		SourceValid.Init(Evaluated.Num() == 0, NumBones);
		for (const FBoneIndexType BoneIndex : Evaluated)
		{
			if (BoneIndex < NumBones)
			{
				SourceValid[BoneIndex] = true;
			}
		}
		for (int32 Index = 0; Index < NumBones; ++Index)
		{
			const int32 Parent = SourceRef.GetParentIndex(Index);
			const FQuat Rotation = SourcePose[Index].GetRotation();
			// never-evaluated bones also hold a zeroed transform
			const bool bEvaluated = Rotation.SizeSquared() > 0.5 && (Parent == INDEX_NONE || !SourcePose[Index].GetLocation().IsNearlyZero(1e-3));
			SourceValid[Index] = SourceValid[Index] && bEvaluated && (Parent == INDEX_NONE || SourceValid[Parent]);
			SourceLocalRotation[Index] = Parent == INDEX_NONE ? Rotation : SourcePose[Parent].GetRotation().Inverse() * Rotation;
			SourcePosition[Index] = SourceToTarget.TransformPosition(SourcePose[Index].GetLocation());
			SourceRotation[Index] = SourceToTargetRotation * Rotation;
		}
		bHasSource = true;
	}

	virtual bool Evaluate(FPoseContext& Output) override
	{
		FCompactPose& Pose = Output.Pose;
		Pose.ResetToRefPose();
		if (!bHasSource)
		{
			return true;
		}
		const FBoneContainer& Bones = Pose.GetBoneContainer();
		auto ToCompact = [&Bones](int32 MeshIndex)
		{
			return MeshIndex == INDEX_NONE ? FCompactPoseBoneIndex(INDEX_NONE) : Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex));
		};

		// 1. FK: the mannequin's local rotations, the part's own bone lengths
		for (const FCompactPoseBoneIndex BoneIndex : Pose.ForEachBoneIndex())
		{
			const int32 MeshIndex = Bones.MakeMeshPoseIndex(BoneIndex).GetInt();
			const int32 SourceIndex = TargetToSource.IsValidIndex(MeshIndex) ? TargetToSource[MeshIndex] : INDEX_NONE;
			if (SourceLocalRotation.IsValidIndex(SourceIndex) && SourceValid[SourceIndex])
			{
				Pose[BoneIndex].SetRotation(SourceLocalRotation[SourceIndex]);
			}
		}

		// 2. root and pelvis where the mannequin's are
		const FCompactPoseBoneIndex RootIndex = ToCompact(TargetRoot);
		FTransform RootTransform = FTransform::Identity;
		if (RootIndex != INDEX_NONE && SourcePosition.IsValidIndex(SourceRoot))
		{
			RootTransform = FTransform(SourceRotation[SourceRoot], SourcePosition[SourceRoot]);
			Pose[RootIndex] = RootTransform;
		}
		const FCompactPoseBoneIndex PelvisIndex = ToCompact(TargetPelvis);
		if (PelvisIndex != INDEX_NONE && SourcePosition.IsValidIndex(SourcePelvis) && Pose.GetParentBoneIndex(PelvisIndex) == RootIndex)
		{
			Pose[PelvisIndex] = FTransform(SourceRotation[SourcePelvis], SourcePosition[SourcePelvis]).GetRelativeTransform(RootTransform);
		}

		// 3. two-bone IK onto the mannequin's hands and feet (alive only: a ragdoll's straight limbs give the solver no
		// stable bend direction, so the elbows / knees flipped between frames)
		if (!bRagdoll && (bArmIK || bLegIK) && Limbs.Num() > 0)
		{
			FCSPose<FCompactPose> ComponentPose;
			ComponentPose.InitPose(Pose);
			TArray<FBoneTransform, TInlineAllocator<12>> Solved;
			for (const FLimb& Limb : Limbs)
			{
				if ((Limb.bArm && !bArmIK) || (!Limb.bArm && !bLegIK))
				{
					continue;
				}
				const FCompactPoseBoneIndex Upper = ToCompact(Limb.Target[0]);
				const FCompactPoseBoneIndex Middle = ToCompact(Limb.Target[1]);
				const FCompactPoseBoneIndex End = ToCompact(Limb.Target[2]);
				if (Upper == INDEX_NONE || Middle == INDEX_NONE || End == INDEX_NONE || !SourcePosition.IsValidIndex(Limb.Source[2]))
				{
					continue;
				}
				FTransform UpperTransform = ComponentPose.GetComponentSpaceTransform(Upper);
				FTransform MiddleTransform = ComponentPose.GetComponentSpaceTransform(Middle);
				FTransform EndTransform = ComponentPose.GetComponentSpaceTransform(End);
				AnimationCore::SolveTwoBoneIK(UpperTransform, MiddleTransform, EndTransform,
					SourcePosition[Limb.Source[1]], SourcePosition[Limb.Source[2]], false, 1.0, 1.0);
				EndTransform.SetRotation(SourceRotation[Limb.Source[2]]);
				Solved.Add(FBoneTransform(Upper, UpperTransform));
				Solved.Add(FBoneTransform(Middle, MiddleTransform));
				Solved.Add(FBoneTransform(End, EndTransform));
			}
			if (Solved.Num() > 0)
			{
				Solved.Sort(FCompareBoneTransformIndex());
				ComponentPose.SafeSetCSBoneTransforms(Solved);
				FCSPose<FCompactPose>::ConvertComponentPosesToLocalPoses(MoveTemp(ComponentPose), Pose);
			}
		}
		return true;
	}
};

FAnimInstanceProxy* UForestOpsFollowPoseAnimInstance::CreateAnimInstanceProxy()
{
	return new FForestOpsFollowPoseProxy(this);
}

void UForestOpsFollowPoseAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete static_cast<FForestOpsFollowPoseProxy*>(InProxy);
}

void UForestOpsFollowPoseAnimInstance::NativeBeginPlay()
{
	Super::NativeBeginPlay();
	TakeOverLeaderPoseFollowers();
}

void UForestOpsFollowPoseAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	// construction scripts / the MetaHuman component may (re)attach followers after BeginPlay: keep checking briefly
	if (FollowerChecksLeft > 0)
	{
		--FollowerChecksLeft;
		TakeOverLeaderPoseFollowers();
	}
}

void UForestOpsFollowPoseAnimInstance::TakeOverLeaderPoseFollowers()
{
	USkeletalMeshComponent* Self = GetSkelMeshComponent();
	AActor* Owner = Self ? Self->GetOwner() : nullptr;
	if (!bDriveLeaderPoseFollowers || !Owner)
	{
		return;
	}
	TInlineComponentArray<USkeletalMeshComponent*> Meshes(Owner);
	for (USkeletalMeshComponent* Mesh : Meshes)
	{
		if (Mesh != Self && Mesh->LeaderPoseComponent.Get() == Self && Mesh->GetSkeletalMeshAsset())
		{
			// the follower then finds this mesh as the first skeletal mesh up its attachment chain
			Mesh->SetLeaderPoseComponent(nullptr);
			Mesh->SetAnimInstanceClass(GetClass());
		}
	}
}
