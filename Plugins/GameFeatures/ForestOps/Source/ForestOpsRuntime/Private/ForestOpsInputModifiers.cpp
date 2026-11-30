// LyraForest: Enhanced Input modifiers used by the ForestOps experience.

#include "ForestOpsInputModifiers.h"

#include "Camera/PlayerCameraManager.h"
#include "EnhancedPlayerInput.h"
#include "GameFramework/PlayerController.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsInputModifiers)

FInputActionValue UForestOpsInputModifierFOVScale::ModifyRaw_Implementation(const UEnhancedPlayerInput* PlayerInput, FInputActionValue CurrentValue, float DeltaTime)
{
	const APlayerController* Controller = PlayerInput ? PlayerInput->GetOuterAPlayerController() : nullptr;
	const APlayerCameraManager* CameraManager = Controller ? Controller->PlayerCameraManager.Get() : nullptr;
	if (!CameraManager || CurrentValue.GetValueType() == EInputActionValueType::Boolean)
	{
		return CurrentValue;
	}
	const float FieldOfView = FMath::Clamp(CameraManager->GetFOVAngle(), 1.f, 170.f);
	if (FieldOfView >= ReferenceFieldOfView)
	{
		return CurrentValue;
	}
	const float Scale = FMath::Tan(FMath::DegreesToRadians(FieldOfView) * 0.5f) / FMath::Tan(FMath::DegreesToRadians(ReferenceFieldOfView) * 0.5f);
	return FInputActionValue(CurrentValue.GetValueType(), CurrentValue.Get<FVector>() * Scale);
}
