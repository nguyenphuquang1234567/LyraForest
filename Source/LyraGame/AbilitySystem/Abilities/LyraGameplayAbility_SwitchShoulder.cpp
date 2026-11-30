// LyraForest extension (not part of Epic's Lyra sample).

#include "LyraGameplayAbility_SwitchShoulder.h"

#include "Camera/LyraCameraComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LyraGameplayAbility_SwitchShoulder)

ULyraGameplayAbility_SwitchShoulder::ULyraGameplayAbility_SwitchShoulder(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	// Purely a view preference: never ask the server.
	InstancingPolicy = EGameplayAbilityInstancingPolicy::InstancedPerActor;
	NetExecutionPolicy = EGameplayAbilityNetExecutionPolicy::LocalOnly;
	ActivationPolicy = ELyraAbilityActivationPolicy::OnInputTriggered;
	ActivationGroup = ELyraAbilityActivationGroup::Independent;
}

void ULyraGameplayAbility_SwitchShoulder::ActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo, const FGameplayEventData* TriggerEventData)
{
	if (ULyraCameraComponent* CameraComponent = ULyraCameraComponent::FindCameraComponent(GetAvatarActorFromActorInfo()))
	{
		CameraComponent->ToggleShoulderSide();
	}

	EndAbility(Handle, ActorInfo, ActivationInfo, /*bReplicateEndAbility=*/ false, /*bWasCancelled=*/ false);
}
