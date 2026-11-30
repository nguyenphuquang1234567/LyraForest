// LyraForest: full-screen hit feedback for the local player.

#pragma once

#include "Components/PawnComponent.h"

#include "ForestOpsDamageFeedbackComponent.generated.h"

class AActor;
class AController;
class APawn;
class SImage;
class UTexture2D;
class ULyraHealthComponent;
struct FSlateBrush;

/**
 * Added to the hero pawn by the ForestOps experience; only the local player's pawn shows anything. Replaces Lyra's
 * directional camera-lens hit effect with a red vignette over the whole screen:
 *  - every hit flashes it, stronger for bigger hits (FullFlashDamage = full strength), fading over ~0.6 s;
 *  - below LowHealthFraction of health the screen edges stay red with a slow pulse, stronger the closer to death.
 * Drawn in Slate below Lyra's HUD, so ammo, health and the scope reticle stay readable.
 */
UCLASS(ClassGroup = (ForestOps), meta = (BlueprintSpawnableComponent))
class UForestOpsDamageFeedbackComponent : public UPawnComponent
{
	GENERATED_BODY()

public:

	UForestOpsDamageFeedbackComponent(const FObjectInitializer& ObjectInitializer);

	/** Screen-size vignette: red, alpha = how strongly each part of the screen is covered (edges opaque, centre clear). */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback")
	TSoftObjectPtr<UTexture2D> VignetteTexture;

	/** Damage of a single hit that gives a full-strength flash (Lyra health is 100). */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback", meta = (ClampMin = 1))
	float FullFlashDamage = 35.f;

	/** Flash strength of the smallest hit, so chip damage still reads. */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback", meta = (ClampMin = 0, ClampMax = 1))
	float MinFlash = 0.4f;

	/** How fast a flash fades (strength per second). */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback", meta = (ClampMin = 0.1))
	float FlashFadeSpeed = 1.7f;

	/** Below this fraction of health the screen edges stay red. */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback", meta = (ClampMin = 0, ClampMax = 1))
	float LowHealthFraction = 0.35f;

	/** Strength of the low-health edges just before death. */
	UPROPERTY(EditAnywhere, Category = "Damage Feedback", meta = (ClampMin = 0, ClampMax = 1))
	float LowHealthStrength = 0.6f;

protected:

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:

	UFUNCTION()
	void HandleControllerChanged(APawn* Pawn, AController* OldController, AController* NewController);

	UFUNCTION()
	void HandleHealthChanged(ULyraHealthComponent* HealthComponent, float OldValue, float NewValue, AActor* Instigator);

	void BindHealth();
	void UnbindHealth();
	void SetOverlayVisible(bool bVisible);

	TWeakObjectPtr<ULyraHealthComponent> Health;
	TSharedPtr<SImage> Overlay;
	TSharedPtr<FSlateBrush> Brush;
	float Flash = 0.f;
	float HealthFraction = 1.f;
	float Clock = 0.f;
	bool bOverlayVisible = false;
};
