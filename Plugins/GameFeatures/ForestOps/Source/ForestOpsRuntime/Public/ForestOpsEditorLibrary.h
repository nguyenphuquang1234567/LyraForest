// LyraForest: small helpers for editor scripting of ForestOps content.

#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"

#include "ForestOpsEditorLibrary.generated.h"

class UPhysicsAsset;
class USkeletalMesh;

UCLASS()
class UForestOpsEditorLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:

	/**
	 * Sets a reflected property from its exported text form, also when it is EditDefaultsOnly on instances, e.g. the
	 * DefaultGameplayExperience of a level's ALyraWorldSettings (the World Settings panel edits it, scripting cannot).
	 * Wraps the change in Modify/PostEditChange and marks the package dirty. Returns false if the property is missing
	 * or the text does not parse.
	 */
	UFUNCTION(BlueprintCallable, Category = "ForestOps|Editor Scripting")
	static bool SetPropertyFromText(UObject* Object, FName PropertyName, const FString& ValueText);

	/**
	 * Exports a reflected property in the text form SetPropertyFromText accepts (also EditDefaultsOnly properties and
	 * nested structs, e.g. a GameplayEffect's Executions or a LyraAbilitySet's GrantedGameplayAbilities), so scripts
	 * can read, edit and re-import values that Python's set_editor_property refuses. Empty if the property is missing.
	 */
	UFUNCTION(BlueprintCallable, Category = "ForestOps|Editor Scripting")
	static FString GetPropertyAsText(UObject* Object, FName PropertyName);

	/**
	 * Every pair of bodies of a physics asset as "BoneA|BoneB|Distance|Collides|Constrained": Distance is the closest
	 * gap in cm between their shapes in the mesh's reference pose (negative = overlapping; capsules and spheres exact,
	 * boxes and tapered capsules approximated by spheres), Collides whether the collision table lets them collide,
	 * Constrained whether a constraint joins them (Chaos never collides those). Python cannot read the table.
	 */
	UFUNCTION(BlueprintCallable, Category = "ForestOps|Editor Scripting")
	static TArray<FString> GetPhysicsAssetBodyPairs(UPhysicsAsset* PhysicsAsset, USkeletalMesh* ReferenceMesh);

	/** Lets two bodies of a physics asset collide or not (collision table). Marks the asset dirty. */
	UFUNCTION(BlueprintCallable, Category = "ForestOps|Editor Scripting")
	static bool SetPhysicsAssetBodiesCollide(UPhysicsAsset* PhysicsAsset, FName BoneA, FName BoneB, bool bCollide);
};
