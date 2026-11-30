// LyraForest: Enhanced Input modifiers used by the ForestOps experience.

#pragma once

#include "InputModifiers.h"

#include "ForestOpsInputModifiers.generated.h"

/**
 * Scales look input with the current field of view so the aim moves the same fraction of the screen per mouse count
 * when zoomed (ratio of tan(FOV/2), "0% monitor distance" matching). Input passes unchanged at ReferenceFieldOfView
 * and wider; added to Lyra's aim-down-sights look mappings (IMC_ADS_Speed) for the magnified sniper optic.
 */
UCLASS(NotBlueprintable, MinimalAPI, meta = (DisplayName = "ForestOps FOV Scale"))
class UForestOpsInputModifierFOVScale : public UInputModifier
{
	GENERATED_BODY()

public:

	UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category = Settings, meta = (ClampMin = 1, ClampMax = 170))
	float ReferenceFieldOfView = 70.f;

protected:

	virtual FInputActionValue ModifyRaw_Implementation(const UEnhancedPlayerInput* PlayerInput, FInputActionValue CurrentValue, float DeltaTime) override;
};
