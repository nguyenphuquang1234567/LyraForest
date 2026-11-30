// LyraForest: small helpers for editor scripting of ForestOps content.

#include "ForestOpsEditorLibrary.h"

#include "Engine/SkeletalMesh.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsConstraintTemplate.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "UObject/UnrealType.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsEditorLibrary)

bool UForestOpsEditorLibrary::SetPropertyFromText(UObject* Object, FName PropertyName, const FString& ValueText)
{
	if (!Object)
	{
		return false;
	}
	FProperty* Property = Object->GetClass()->FindPropertyByName(PropertyName);
	if (!Property)
	{
		return false;
	}

	Object->Modify();
#if WITH_EDITOR
	Object->PreEditChange(Property);
#endif
	void* ValuePtr = Property->ContainerPtrToValuePtr<void>(Object);
	const TCHAR* End = Property->ImportText_Direct(*ValueText, ValuePtr, Object, PPF_None);
#if WITH_EDITOR
	FPropertyChangedEvent ChangedEvent(Property, EPropertyChangeType::ValueSet);
	Object->PostEditChangeProperty(ChangedEvent);
#endif
	Object->MarkPackageDirty();
	return End != nullptr;
}

FString UForestOpsEditorLibrary::GetPropertyAsText(UObject* Object, FName PropertyName)
{
	FString Out;
	if (!Object)
	{
		return Out;
	}
	if (const FProperty* Property = Object->GetClass()->FindPropertyByName(PropertyName))
	{
		const void* ValuePtr = Property->ContainerPtrToValuePtr<void>(Object);
		Property->ExportTextItem_Direct(Out, ValuePtr, nullptr, Object, PPF_None);
	}
	return Out;
}

namespace ForestOpsPhysicsAssetPairs
{
	struct FPairSphere
	{
		FVector Center;
		double Radius;
	};

	/** Spheres covering a body's shapes, in component space of the reference pose. */
	static void CollectSpheres(const FKAggregateGeom& Geom, const FTransform& BoneTM, TArray<FPairSphere>& Out)
	{
		for (const FKSphereElem& Sphere : Geom.SphereElems)
		{
			Out.Add({BoneTM.TransformPosition(Sphere.Center), Sphere.Radius});
		}
		for (const FKSphylElem& Capsule : Geom.SphylElems)
		{
			const FTransform TM = Capsule.GetTransform() * BoneTM;
			const int32 Steps = FMath::Max(1, FMath::CeilToInt(Capsule.Length / FMath::Max(1.0f, Capsule.Radius * 0.5f)));
			for (int32 i = 0; i <= Steps; ++i)
			{
				const double Z = -0.5 * Capsule.Length + Capsule.Length * double(i) / double(Steps);
				Out.Add({TM.TransformPosition(FVector(0.0, 0.0, Z)), Capsule.Radius});
			}
		}
		for (const FKTaperedCapsuleElem& Capsule : Geom.TaperedCapsuleElems)
		{
			const FTransform TM = Capsule.GetTransform() * BoneTM;
			const int32 Steps = 8;
			for (int32 i = 0; i <= Steps; ++i)
			{
				const double Alpha = double(i) / double(Steps);
				const double Z = -0.5 * Capsule.Length + Capsule.Length * Alpha;
				Out.Add({TM.TransformPosition(FVector(0.0, 0.0, Z)), FMath::Lerp(double(Capsule.Radius0), double(Capsule.Radius1), Alpha)});
			}
		}
		for (const FKBoxElem& Box : Geom.BoxElems)
		{
			// Spheres of the smallest half extent on a grid through the box (slightly inside its corners).
			const FTransform TM = Box.GetTransform() * BoneTM;
			const FVector Half(0.5 * Box.X, 0.5 * Box.Y, 0.5 * Box.Z);
			const double R = FMath::Max(0.5, Half.GetMin());
			const FIntVector N(FMath::Max(1, FMath::CeilToInt((Half.X - R) / R) + 1), FMath::Max(1, FMath::CeilToInt((Half.Y - R) / R) + 1), FMath::Max(1, FMath::CeilToInt((Half.Z - R) / R) + 1));
			for (int32 ix = 0; ix < N.X; ++ix)
			for (int32 iy = 0; iy < N.Y; ++iy)
			for (int32 iz = 0; iz < N.Z; ++iz)
			{
				const FVector Local(
					N.X > 1 ? FMath::Lerp(-(Half.X - R), Half.X - R, double(ix) / double(N.X - 1)) : 0.0,
					N.Y > 1 ? FMath::Lerp(-(Half.Y - R), Half.Y - R, double(iy) / double(N.Y - 1)) : 0.0,
					N.Z > 1 ? FMath::Lerp(-(Half.Z - R), Half.Z - R, double(iz) / double(N.Z - 1)) : 0.0);
				Out.Add({TM.TransformPosition(Local), R});
			}
		}
	}
}

TArray<FString> UForestOpsEditorLibrary::GetPhysicsAssetBodyPairs(UPhysicsAsset* PhysicsAsset, USkeletalMesh* ReferenceMesh)
{
	using namespace ForestOpsPhysicsAssetPairs;
	TArray<FString> Result;
	if (!PhysicsAsset || !ReferenceMesh)
	{
		return Result;
	}

	// Component-space reference pose.
	const FReferenceSkeleton& RefSkeleton = ReferenceMesh->GetRefSkeleton();
	const TArray<FTransform>& LocalPose = RefSkeleton.GetRefBonePose();
	TArray<FTransform> ComponentPose;
	ComponentPose.SetNum(LocalPose.Num());
	for (int32 Bone = 0; Bone < LocalPose.Num(); ++Bone)
	{
		const int32 Parent = RefSkeleton.GetParentIndex(Bone);
		ComponentPose[Bone] = Parent == INDEX_NONE ? LocalPose[Bone] : LocalPose[Bone] * ComponentPose[Parent];
	}

	const int32 NumBodies = PhysicsAsset->SkeletalBodySetups.Num();
	TArray<TArray<FPairSphere>> Spheres;
	Spheres.SetNum(NumBodies);
	for (int32 Body = 0; Body < NumBodies; ++Body)
	{
		const USkeletalBodySetup* Setup = PhysicsAsset->SkeletalBodySetups[Body];
		const int32 Bone = Setup ? RefSkeleton.FindBoneIndex(Setup->BoneName) : INDEX_NONE;
		if (Bone != INDEX_NONE)
		{
			CollectSpheres(Setup->AggGeom, ComponentPose[Bone], Spheres[Body]);
		}
	}

	TSet<TPair<FName, FName>> Constrained;
	for (const UPhysicsConstraintTemplate* Constraint : PhysicsAsset->ConstraintSetup)
	{
		if (Constraint)
		{
			const FName A = Constraint->DefaultInstance.ConstraintBone1;
			const FName B = Constraint->DefaultInstance.ConstraintBone2;
			Constrained.Add(A.LexicalLess(B) ? TPair<FName, FName>(A, B) : TPair<FName, FName>(B, A));
		}
	}

	for (int32 A = 0; A < NumBodies; ++A)
	{
		for (int32 B = A + 1; B < NumBodies; ++B)
		{
			double Gap = TNumericLimits<double>::Max();
			for (const FPairSphere& SA : Spheres[A])
			{
				for (const FPairSphere& SB : Spheres[B])
				{
					Gap = FMath::Min(Gap, FVector::Dist(SA.Center, SB.Center) - SA.Radius - SB.Radius);
				}
			}
			const FName NameA = PhysicsAsset->SkeletalBodySetups[A]->BoneName;
			const FName NameB = PhysicsAsset->SkeletalBodySetups[B]->BoneName;
			const bool bConstrained = Constrained.Contains(NameA.LexicalLess(NameB) ? TPair<FName, FName>(NameA, NameB) : TPair<FName, FName>(NameB, NameA));
			Result.Add(FString::Printf(TEXT("%s|%s|%.2f|%d|%d"), *NameA.ToString(), *NameB.ToString(), Gap,
				PhysicsAsset->IsCollisionEnabled(A, B) ? 1 : 0, bConstrained ? 1 : 0));
		}
	}
	return Result;
}

bool UForestOpsEditorLibrary::SetPhysicsAssetBodiesCollide(UPhysicsAsset* PhysicsAsset, FName BoneA, FName BoneB, bool bCollide)
{
	if (!PhysicsAsset)
	{
		return false;
	}
	const int32 A = PhysicsAsset->FindBodyIndex(BoneA);
	const int32 B = PhysicsAsset->FindBodyIndex(BoneB);
	if (A == INDEX_NONE || B == INDEX_NONE || A == B)
	{
		return false;
	}
	PhysicsAsset->Modify();
	if (bCollide)
	{
		PhysicsAsset->EnableCollision(A, B);
	}
	else
	{
		PhysicsAsset->DisableCollision(A, B);
	}
	PhysicsAsset->MarkPackageDirty();
	return true;
}
