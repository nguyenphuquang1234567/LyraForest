// LyraForest: magnified optic for scoped weapons (the ForestOps marksman rifle) on top of Lyra's aim-down-sights.

#include "ForestOpsScopeComponent.h"

#include "AbilitySystemBlueprintLibrary.h"
#include "AbilitySystemComponent.h"
#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetLayoutLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Components/PanelWidget.h"
#include "Components/SlateWrapperTypes.h"
#include "Brushes/SlateImageBrush.h"
#include "Camera/LyraCameraComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Equipment/LyraEquipmentManagerComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "NativeGameplayTags.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestOpsScopeComponent)

// Lyra's GA_ADS owns this tag while aiming down sights (its ActivationOwnedTags)
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_ForestOps_AimingDownSights, "Event.Movement.ADS");

namespace ForestOpsScope
{
	// ULyraCameraComponent / ULyraRangedWeaponInstance are not exported from LyraGame: look the classes up by path
	// (only inline members of the camera component are used)
	static UClass* LyraClass(const TCHAR* Path)
	{
		return FindObject<UClass>(nullptr, Path);
	}

	static ULyraCameraComponent* FindCamera(const APawn* Pawn)
	{
		static UClass* CameraClass = LyraClass(TEXT("/Script/LyraGame.LyraCameraComponent"));
		UActorComponent* Component = (Pawn && CameraClass) ? Pawn->FindComponentByClass(CameraClass) : nullptr;
		return static_cast<ULyraCameraComponent*>(Component);
	}
}

UForestOpsScopeComponent::UForestOpsScopeComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;		// after the weapon / ability updates, before the camera update
	SetIsReplicatedByDefault(false);

	ScopeFieldOfView.Add(TSoftClassPtr<ULyraEquipmentInstance>(FSoftObjectPath(TEXT("/ForestOps/Weapons/Sniper/B_WeaponInstance_Sniper.B_WeaponInstance_Sniper_C"))), 16.f);
	ReticleTexture = TSoftObjectPtr<UTexture2D>(FSoftObjectPath(TEXT("/ForestOps/UI/T_ForestScopeReticle.T_ForestScopeReticle")));
}

void UForestOpsScopeComponent::BeginPlay()
{
	Super::BeginPlay();
	// the experience adds this component when the pawn spawns, before it is possessed: follow possession changes and
	// only tick for the local player's pawn
	if (APawn* Pawn = GetPawn<APawn>())
	{
		Pawn->ReceiveControllerChangedDelegate.AddDynamic(this, &ThisClass::HandleControllerChanged);
		HandleControllerChanged(Pawn, nullptr, Pawn->GetController());
	}
}

void UForestOpsScopeComponent::HandleControllerChanged(APawn* Pawn, AController* OldController, AController* NewController)
{
	const bool bLocalPlayer = Pawn && NewController && NewController->IsLocalPlayerController();
	SetComponentTickEnabled(bLocalPlayer);
	if (!bLocalPlayer)
	{
		ScopeAlpha = 0.f;
		SetScoped(false);
	}
}

void UForestOpsScopeComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	SetScoped(false);
	Super::EndPlay(EndPlayReason);
}

float UForestOpsScopeComponent::FindScopedFieldOfView() const
{
	static UClass* RangedWeaponClass = ForestOpsScope::LyraClass(TEXT("/Script/LyraGame.LyraRangedWeaponInstance"));
	const APawn* Pawn = GetPawn<APawn>();
	ULyraEquipmentManagerComponent* Equipment = Pawn ? Pawn->FindComponentByClass<ULyraEquipmentManagerComponent>() : nullptr;
	const UObject* Weapon = (Equipment && RangedWeaponClass) ? reinterpret_cast<const UObject*>(Equipment->GetFirstInstanceOfType(RangedWeaponClass)) : nullptr;
	if (!Weapon)
	{
		return 0.f;
	}
	const float* Found = ScopeFieldOfView.Find(TSoftClassPtr<ULyraEquipmentInstance>(Weapon->GetClass()));
	return Found ? *Found : 0.f;
}

void UForestOpsScopeComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	APawn* Pawn = GetPawn<APawn>();
	ULyraCameraComponent* Camera = ForestOpsScope::FindCamera(Pawn);
	if (!Pawn || !Camera || !Pawn->IsLocallyControlled())
	{
		SetScoped(false);
		return;
	}

	const UAbilitySystemComponent* Abilities = UAbilitySystemBlueprintLibrary::GetAbilitySystemComponent(Pawn);
	const bool bAiming = Abilities && Abilities->HasMatchingGameplayTag(TAG_ForestOps_AimingDownSights);
	const float ScopedFOV = FindScopedFieldOfView();
	if (ScopedFOV > 0.f)
	{
		ActiveScopeFieldOfView = ScopedFOV;
	}
	// ease in over ~0.25 s (Lyra's ADS camera blend is 0.22 s), out a little faster
	const float Target = (bAiming && ScopedFOV > 0.f) ? 1.f : 0.f;
	ScopeAlpha = FMath::FInterpConstantTo(ScopeAlpha, Target, DeltaTime, Target > ScopeAlpha ? 4.f : 6.f);

	if (ScopeAlpha > 0.f && ActiveScopeFieldOfView > 0.f)
	{
		// smoothstep so the magnification eases in like the ADS camera move
		const float Eased = ScopeAlpha * ScopeAlpha * (3.f - 2.f * ScopeAlpha);
		Camera->AddFieldOfViewOffset((ActiveScopeFieldOfView - AimCameraFieldOfView) * Eased);
	}
	SetScoped(ScopeAlpha >= OverlayAlpha);
}

void UForestOpsScopeComponent::SetScoped(bool bScoped)
{
	if (bScoped == bScopedView)
	{
		return;
	}
	bScopedView = bScoped;
	SetOwnMeshesHidden(bScoped);
	SetLyraReticleHidden(bScoped);

	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = World ? World->GetGameViewport() : nullptr;
	if (!bScoped)
	{
		if (Viewport && OverlayWidget.IsValid())
		{
			Viewport->RemoveViewportWidgetContent(OverlayWidget.ToSharedRef());
		}
		OverlayWidget.Reset();
		return;
	}
	if (!Viewport)
	{
		return;
	}
	UTexture2D* Texture = ReticleTexture.LoadSynchronous();
	if (!Texture)
	{
		return;
	}
	if (!ReticleBrush.IsValid())
	{
		ReticleBrush = MakeShared<FSlateImageBrush>(Texture, FVector2D(Texture->GetSizeX(), Texture->GetSizeY()));
	}

	// lens square = viewport height (in Slate units), black bars fill the sides
	TWeakObjectPtr<UGameViewportClient> WeakViewport(Viewport);
	TWeakObjectPtr<UWorld> WeakWorld(World);
	auto LensSize = [WeakViewport, WeakWorld]() -> FOptionalSize
	{
		FVector2D Size(1080.0, 1080.0);
		float Scale = 1.f;
		if (UGameViewportClient* GVC = WeakViewport.Get())
		{
			GVC->GetViewportSize(Size);
		}
		if (UWorld* W = WeakWorld.Get())
		{
			Scale = FMath::Max(UWidgetLayoutLibrary::GetViewportScale(W), 0.01f);
		}
		return FOptionalSize(Size.Y / Scale);
	};
	const FSlateBrush* Black = FCoreStyle::Get().GetBrush("WhiteBrush");
	OverlayWidget = SNew(SHorizontalBox)
		.Visibility(EVisibility::HitTestInvisible)
		+ SHorizontalBox::Slot().FillWidth(1.f)
		[
			SNew(SImage).Image(Black).ColorAndOpacity(FLinearColor::Black)
		]
		+ SHorizontalBox::Slot().AutoWidth()
		[
			SNew(SBox).WidthOverride_Lambda(LensSize).HeightOverride_Lambda(LensSize)
			[
				SNew(SImage).Image(ReticleBrush.Get())
			]
		]
		+ SHorizontalBox::Slot().FillWidth(1.f)
		[
			SNew(SImage).Image(Black).ColorAndOpacity(FLinearColor::Black)
		];
	// below Lyra's HUD layer (ammo, health and the hit markers stay visible)
	Viewport->AddViewportWidgetContent(OverlayWidget.ToSharedRef(), -10);
}

void UForestOpsScopeComponent::SetLyraReticleHidden(bool bHide)
{
	if (!bHide)
	{
		for (const TPair<TWeakObjectPtr<UWidget>, ESlateVisibility>& Entry : HiddenReticleParts)
		{
			if (UWidget* Widget = Entry.Key.Get())
			{
				Widget->SetVisibility(Entry.Value);
			}
		}
		HiddenReticleParts.Reset();
		return;
	}
	// Lyra's reticle host spawns the equipped weapon's ULyraReticleWidgetBase widgets (crosshair, spread brackets,
	// hit markers) into the HUD; under the optic only the hit markers make sense
	static UClass* ReticleClass = ForestOpsScope::LyraClass(TEXT("/Script/LyraGame.LyraReticleWidgetBase"));
	if (!ReticleClass)
	{
		return;
	}
	TArray<UUserWidget*> Reticles;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(this, Reticles, ReticleClass, /*TopLevelOnly=*/false);
	for (UUserWidget* Reticle : Reticles)
	{
		HideReticleParts(Reticle);
	}
}

void UForestOpsScopeComponent::HideReticleParts(UUserWidget* Reticle)
{
	static UClass* HitMarkerClass = ForestOpsScope::LyraClass(TEXT("/Script/LyraGame.HitMarkerConfirmationWidget"));
	if (!Reticle || !Reticle->WidgetTree)
	{
		return;
	}
	// collapse the visible leaves (images, circumference markers); panels stay so the hit markers inside keep their layout
	Reticle->WidgetTree->ForEachWidget([this](UWidget* Widget)
	{
		if (UUserWidget* Nested = Cast<UUserWidget>(Widget))
		{
			HideReticleParts(Nested);
			return;
		}
		const ESlateVisibility Visibility = Widget->GetVisibility();
		const bool bShown = Visibility != ESlateVisibility::Collapsed && Visibility != ESlateVisibility::Hidden;
		if (bShown && !Widget->IsA<UPanelWidget>() && !(HitMarkerClass && Widget->IsA(HitMarkerClass)))
		{
			HiddenReticleParts.Emplace(Widget, Visibility);
			Widget->SetVisibility(ESlateVisibility::Collapsed);
		}
	});
}

void UForestOpsScopeComponent::SetOwnMeshesHidden(bool bHide)
{
	if (!bHide)
	{
		for (const TWeakObjectPtr<UPrimitiveComponent>& Component : HiddenComponents)
		{
			if (UPrimitiveComponent* Primitive = Component.Get())
			{
				Primitive->SetHiddenInGame(false);
			}
		}
		HiddenComponents.Reset();
		return;
	}
	APawn* Pawn = GetPawn<APawn>();
	if (!Pawn)
	{
		return;
	}
	// the hidden animation mannequin keeps driving the cosmetic part, so leave the character's own mesh alone
	const USceneComponent* DriverMesh = Cast<ACharacter>(Pawn) ? Cast<ACharacter>(Pawn)->GetMesh() : nullptr;
	auto HideActor = [this, DriverMesh](AActor* Actor)
	{
		Actor->ForEachComponent<UPrimitiveComponent>(/*bIncludeFromChildActors=*/true, [this, DriverMesh](UPrimitiveComponent* Primitive)
		{
			if (Primitive != DriverMesh && Primitive->IsVisible() && !Primitive->bHiddenInGame)
			{
				Primitive->SetHiddenInGame(true);
				HiddenComponents.Add(Primitive);
			}
		});
	};
	HideActor(Pawn);
	TArray<AActor*> Attached;
	Pawn->GetAttachedActors(Attached, /*bResetArray=*/true, /*bRecursivelyIncludeAttachedActors=*/true);
	for (AActor* Actor : Attached)
	{
		HideActor(Actor);
	}
}
