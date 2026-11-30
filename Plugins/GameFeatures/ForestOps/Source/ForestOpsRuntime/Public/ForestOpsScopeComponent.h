// LyraForest: magnified optic for scoped weapons (the ForestOps marksman rifle) on top of Lyra's aim-down-sights.

#pragma once

#include "Components/PawnComponent.h"
#include "Templates/SubclassOf.h"

#include "ForestOpsScopeComponent.generated.h"

class AController;
class APawn;
class SWidget;
class UPrimitiveComponent;
class UTexture2D;
class UUserWidget;
class UWidget;
class ULyraEquipmentInstance;
enum class ESlateVisibility : uint8;
struct FSlateBrush;

/**
 * Added to the hero pawn by the ForestOps experience (local player only does anything). While Lyra's GA_ADS is active
 * (it owns the tag Event.Movement.ADS) and the equipped weapon instance has an entry in ScopeFieldOfView:
 *  - the view narrows to that field of view through ULyraCameraComponent::AddFieldOfViewOffset, eased in over about
 *    the length of Lyra's ADS camera blend;
 *  - once the zoom is (almost) complete a scope overlay is drawn over the game view (round, black outside, the reticle
 *    texture), sized to the viewport height so it stays circular at any aspect ratio, below Lyra's HUD;
 *  - the pawn's own meshes (character part, weapon) are hidden so the shoulder-camera does not look through the head;
 *  - Lyra's crosshair (the weapon's ULyraReticleWidgetBase widgets) is collapsed, its hit markers stay visible.
 * Mouse / stick sensitivity follows the field of view through UForestOpsInputModifierFOVScale on the ADS mappings.
 */
UCLASS(ClassGroup = (ForestOps), meta = (BlueprintSpawnableComponent))
class UForestOpsScopeComponent : public UPawnComponent
{
	GENERATED_BODY()

public:

	UForestOpsScopeComponent(const FObjectInitializer& ObjectInitializer);

	/** Weapon instance classes with a magnified optic -> horizontal field of view (degrees) when fully scoped. */
	UPROPERTY(EditAnywhere, Category = "Scope")
	TMap<TSoftClassPtr<ULyraEquipmentInstance>, float> ScopeFieldOfView;

	/** Horizontal field of view of Lyra's ADS camera mode (CM_ThirdPersonADS). */
	UPROPERTY(EditAnywhere, Category = "Scope")
	float AimCameraFieldOfView = 70.f;

	/** Square RGBA reticle: transparent lens, black outside the circle. */
	UPROPERTY(EditAnywhere, Category = "Scope")
	TSoftObjectPtr<UTexture2D> ReticleTexture;

	/** Zoom alpha above which the overlay is shown and the own meshes hidden. */
	UPROPERTY(EditAnywhere, Category = "Scope", meta = (ClampMin = 0, ClampMax = 1))
	float OverlayAlpha = 0.85f;

	/** Current zoom amount 0..1 (read by UI / audio if needed). */
	UFUNCTION(BlueprintPure, Category = "Scope")
	float GetScopeAlpha() const { return ScopeAlpha; }

protected:

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:

	UFUNCTION()
	void HandleControllerChanged(APawn* Pawn, AController* OldController, AController* NewController);

	float FindScopedFieldOfView() const;
	void SetScoped(bool bScoped);
	void SetOwnMeshesHidden(bool bHide);
	void SetLyraReticleHidden(bool bHide);
	void HideReticleParts(UUserWidget* Reticle);

	float ScopeAlpha = 0.f;
	float ActiveScopeFieldOfView = 0.f;
	bool bScopedView = false;

	TSharedPtr<SWidget> OverlayWidget;
	TSharedPtr<FSlateBrush> ReticleBrush;
	TArray<TWeakObjectPtr<UPrimitiveComponent>> HiddenComponents;
	TArray<TPair<TWeakObjectPtr<UWidget>, ESlateVisibility>> HiddenReticleParts;
};
