// LyraForest: parent class of the soldier body's anim BP (runtime IK retargeting from Lyra's hidden mannequin).

#include "ForestOpsBodyAnimInstance.h"

#include "Components/LODSyncComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "ForestOpsFollowPoseAnimInstance.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Pawn.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsBodyAnimInstance)

namespace ForestOpsBody
{
	/** Same search as Retarget Pose From Mesh in "Parent Skeletal Mesh Component" mode. */
	static USkeletalMeshComponent* FindSource(const USkeletalMeshComponent* Body)
	{
		for (USceneComponent* Parent = Body->GetAttachParent(); Parent; Parent = Parent->GetAttachParent())
		{
			if (USkeletalMeshComponent* Mesh = Cast<USkeletalMeshComponent>(Parent))
			{
				return Mesh;
			}
		}
		return nullptr;
	}

	static bool IsAttachedUnder(const USceneComponent* Component, const USceneComponent* Ancestor)
	{
		for (const USceneComponent* Parent = Component->GetAttachParent(); Parent; Parent = Parent->GetAttachParent())
		{
			if (Parent == Ancestor)
			{
				return true;
			}
		}
		return false;
	}
}

void UForestOpsBodyAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	AttachedMeshChecksLeft = 30;
	UpdateSource();
}

void UForestOpsBodyAnimInstance::NativeBeginPlay()
{
	Super::NativeBeginPlay();
	UpdateSource();
	UpdateAttachedMeshes();
}

void UForestOpsBodyAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	if (UpdateSource())
	{
		AttachedMeshChecksLeft = 30;
	}
	if (AttachedMeshChecksLeft > 0)
	{
		--AttachedMeshChecksLeft;
		UpdateAttachedMeshes();
	}
	UpdateLocalPlayerDetail();
}

void UForestOpsBodyAnimInstance::UpdateLocalPlayerDetail()
{
	USkeletalMeshComponent* Body = GetSkelMeshComponent();
	AActor* Part = Body ? Body->GetOwner() : nullptr;
	if (!Part)
	{
		return;
	}
	// the part actor hangs under the pawn's mesh (Lyra character parts are child actors)
	const APawn* Pawn = Cast<APawn>(Part->GetAttachParentActor());
	const bool bFullDetail = bLocalPlayerAtFullDetail && Pawn && Pawn->IsPlayerControlled() && Pawn->IsLocallyControlled();
	if (bFullDetail == bFullDetailApplied)
	{
		return;
	}
	bFullDetailApplied = bFullDetail;
	if (ULODSyncComponent* Sync = Part->FindComponentByClass<ULODSyncComponent>())
	{
		// MetaHuman parts sync the LODs of body, face, outfit and grooms: force through it, it would undo a forced LOD
		// set on the meshes themselves
		Sync->ForcedLOD = bFullDetail ? 0 : -1;
	}
	else
	{
		Body->SetForcedLOD(bFullDetail ? 1 : 0);
	}
}

bool UForestOpsBodyAnimInstance::UpdateSource()
{
	USkeletalMeshComponent* Body = GetSkelMeshComponent();
	if (!Body)
	{
		return false;
	}
	USkeletalMeshComponent* Source = ForestOpsBody::FindSource(Body);
	if (Source == SourceMesh.Get())
	{
		return false;
	}
	if (USkeletalMeshComponent* Previous = SourceMesh.Get())
	{
		Body->RemoveTickPrerequisiteComponent(Previous);
	}
	SourceMesh = Source;
	if (Source)
	{
		Body->AddTickPrerequisiteComponent(Source);
		Body->SetTickGroup(TG_PostPhysics);
	}
	return true;
}

void UForestOpsBodyAnimInstance::UpdateAttachedMeshes()
{
	USkeletalMeshComponent* Body = GetSkelMeshComponent();
	AActor* Owner = Body ? Body->GetOwner() : nullptr;
	if (!Owner)
	{
		return;
	}
	TInlineComponentArray<USkeletalMeshComponent*> Meshes(Owner);
	for (USkeletalMeshComponent* Mesh : Meshes)
	{
		if (Mesh == Body || !Mesh->GetSkeletalMeshAsset())
		{
			continue;
		}
		if (bDriveLeaderPoseFollowers && Mesh->LeaderPoseComponent.Get() == Body)
		{
			// the follower then copies this mesh, the first skeletal mesh up its attachment chain (and orders itself
			// after it)
			Mesh->SetLeaderPoseComponent(nullptr);
			Mesh->SetAnimInstanceClass(UForestOpsFollowPoseAnimInstance::StaticClass());
		}
		// e.g. the MetaHuman face, whose anim BP copies the head and neck from this mesh: one frame behind otherwise
		if (ForestOpsBody::IsAttachedUnder(Mesh, Body) && !OrderedMeshes.Contains(Mesh))
		{
			Mesh->AddTickPrerequisiteComponent(Body);
			OrderedMeshes.Add(Mesh);
		}
	}
}
