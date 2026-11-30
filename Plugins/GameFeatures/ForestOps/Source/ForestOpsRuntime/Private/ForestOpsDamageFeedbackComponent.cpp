// LyraForest: full-screen hit feedback for the local player.

#include "ForestOpsDamageFeedbackComponent.h"

#include "Brushes/SlateImageBrush.h"
#include "Character/LyraHealthComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "Widgets/Images/SImage.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsDamageFeedbackComponent)

namespace ForestOpsDamageFeedback
{
	// above the game and the scope overlay (-10), below Lyra's HUD layers
	static constexpr int32 ViewportZOrder = -5;
}

UForestOpsDamageFeedbackComponent::UForestOpsDamageFeedbackComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = false;
	SetIsReplicatedByDefault(false);
	VignetteTexture = TSoftObjectPtr<UTexture2D>(FSoftObjectPath(TEXT("/ForestOps/UI/T_ForestDamageVignette.T_ForestDamageVignette")));
}

void UForestOpsDamageFeedbackComponent::BeginPlay()
{
	Super::BeginPlay();
	// added when the pawn spawns, before possession: follow possession and only run for the local player's pawn
	if (APawn* Pawn = GetPawn<APawn>())
	{
		Pawn->ReceiveControllerChangedDelegate.AddDynamic(this, &ThisClass::HandleControllerChanged);
		HandleControllerChanged(Pawn, nullptr, Pawn->GetController());
	}
}

void UForestOpsDamageFeedbackComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UnbindHealth();
	SetOverlayVisible(false);
	Super::EndPlay(EndPlayReason);
}

void UForestOpsDamageFeedbackComponent::HandleControllerChanged(APawn* Pawn, AController* OldController, AController* NewController)
{
	const bool bLocalPlayer = Pawn && NewController && NewController->IsLocalPlayerController();
	SetComponentTickEnabled(bLocalPlayer);
	if (bLocalPlayer)
	{
		BindHealth();
	}
	else
	{
		UnbindHealth();
		Flash = 0.f;
		SetOverlayVisible(false);
	}
}

void UForestOpsDamageFeedbackComponent::BindHealth()
{
	if (Health.IsValid())
	{
		return;
	}
	if (ULyraHealthComponent* HealthComponent = ULyraHealthComponent::FindHealthComponent(GetOwner()))
	{
		Health = HealthComponent;
		HealthComponent->OnHealthChanged.AddDynamic(this, &ThisClass::HandleHealthChanged);
		HealthFraction = HealthComponent->GetHealthNormalized();
	}
}

void UForestOpsDamageFeedbackComponent::UnbindHealth()
{
	if (ULyraHealthComponent* HealthComponent = Health.Get())
	{
		HealthComponent->OnHealthChanged.RemoveDynamic(this, &ThisClass::HandleHealthChanged);
	}
	Health.Reset();
}

void UForestOpsDamageFeedbackComponent::HandleHealthChanged(ULyraHealthComponent* HealthComponent, float OldValue, float NewValue, AActor* Instigator)
{
	const float MaxHealth = HealthComponent ? FMath::Max(HealthComponent->GetMaxHealth(), 1.f) : 100.f;
	HealthFraction = FMath::Clamp(NewValue / MaxHealth, 0.f, 1.f);
	const float Damage = OldValue - NewValue;
	if (Damage > 0.f)
	{
		Flash = FMath::Max(Flash, FMath::Clamp(Damage / FullFlashDamage, MinFlash, 1.f));
	}
}

void UForestOpsDamageFeedbackComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (!Health.IsValid())
	{
		// the health component is added by the experience: it can show up after possession
		BindHealth();
	}

	Clock += DeltaTime;
	Flash = FMath::Max(0.f, Flash - FlashFadeSpeed * DeltaTime);

	float LowHealth = 0.f;
	if (HealthFraction > 0.f && HealthFraction < LowHealthFraction)
	{
		const float Closeness = 1.f - HealthFraction / LowHealthFraction;
		const float Pulse = 0.85f + 0.15f * FMath::Sin(Clock * 3.5f);
		LowHealth = LowHealthStrength * FMath::Sqrt(Closeness) * Pulse;
	}
	const float Alpha = FMath::Clamp(FMath::Max(Flash, LowHealth), 0.f, 1.f);

	SetOverlayVisible(Alpha > 0.01f);
	if (Overlay.IsValid())
	{
		Overlay->SetColorAndOpacity(FLinearColor(1.f, 1.f, 1.f, Alpha));
	}
}

void UForestOpsDamageFeedbackComponent::SetOverlayVisible(bool bVisible)
{
	if (bVisible == bOverlayVisible)
	{
		return;
	}
	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = World ? World->GetGameViewport() : nullptr;
	if (!bVisible)
	{
		if (Viewport && Overlay.IsValid())
		{
			Viewport->RemoveViewportWidgetContent(Overlay.ToSharedRef());
		}
		bOverlayVisible = false;
		return;
	}
	if (!Viewport)
	{
		return;
	}
	if (!Overlay.IsValid())
	{
		UTexture2D* Texture = VignetteTexture.LoadSynchronous();
		if (!Texture)
		{
			return;
		}
		Brush = MakeShared<FSlateImageBrush>(Texture, FVector2D(Texture->GetSizeX(), Texture->GetSizeY()));
		Overlay = SNew(SImage).Image(Brush.Get()).Visibility(EVisibility::HitTestInvisible);
	}
	// the viewport overlay slot fills the whole game view, so the vignette stretches to the screen
	Viewport->AddViewportWidgetContent(Overlay.ToSharedRef(), ForestOpsDamageFeedback::ViewportZOrder);
	bOverlayVisible = true;
}
