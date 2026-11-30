// LyraForest extension (not part of Epic's Lyra sample).

#pragma once

#include "LyraGameplayAbility.h"

#include "LyraGameplayAbility_SwitchShoulder.generated.h"

/**
 * ULyraGameplayAbility_SwitchShoulder
 *
 *	Local-only, input-triggered ability that swaps the third-person camera between the right and the left shoulder.
 *	Grant it from an ability set with an input tag (e.g. InputTag.Camera.SwitchShoulder); the camera modes ease the
 *	lateral offset over (see ULyraCameraMode_ThirdPerson::ShoulderSwapSpeed). Aim traces start at the camera, so
 *	hit registration is unaffected by the side.
 */
UCLASS()
class ULyraGameplayAbility_SwitchShoulder : public ULyraGameplayAbility
{
	GENERATED_BODY()

public:

	ULyraGameplayAbility_SwitchShoulder(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

protected:

	virtual void ActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo,
		const FGameplayAbilityActivationInfo ActivationInfo, const FGameplayEventData* TriggerEventData) override;
};
