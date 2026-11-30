// LyraForest: a tougher, self-healing player soldier and weapons whose spare ammo refills (see ForestOpsRegenComponent.h).

#include "ForestOpsRegenComponent.h"

#include "AbilitySystem/Attributes/LyraHealthSet.h"
#include "AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "Character/LyraHealthComponent.h"
#include "Engine/World.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "Inventory/LyraInventoryItemInstance.h"
#include "Inventory/LyraInventoryManagerComponent.h"
#include "UObject/UnrealType.h"

DEFINE_LOG_CATEGORY_STATIC(LogForestOpsRegen, Log, All);

namespace ForestOpsRegen
{
	/**
	 * Calls a UFUNCTION of a Lyra inventory item instance taking (FGameplayTag Tag [, int32 StackCount]) and returning
	 * an int32 or nothing: GetStatTagStackCount, AddStatTagStack (the class is not exported from LyraGame).
	 */
	static int32 CallStatFunction(UObject* Item, FName FunctionName, const FGameplayTag& Tag, int32 StackCount = 0)
	{
		UFunction* Function = Item ? Item->FindFunction(FunctionName) : nullptr;
		if (Function == nullptr)
		{
			return 0;
		}
		uint8* Params = static_cast<uint8*>(FMemory_Alloca_Aligned(FMath::Max<int32>(Function->ParmsSize, 1), Function->GetMinAlignment()));
		FMemory::Memzero(Params, Function->ParmsSize);
		for (TFieldIterator<FProperty> It(Function); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			It->InitializeValue_InContainer(Params);
		}
		if (const FStructProperty* TagParam = CastField<FStructProperty>(Function->FindPropertyByName(TEXT("Tag"))))
		{
			*TagParam->ContainerPtrToValuePtr<FGameplayTag>(Params) = Tag;
		}
		if (const FIntProperty* CountParam = CastField<FIntProperty>(Function->FindPropertyByName(TEXT("StackCount"))))
		{
			*CountParam->ContainerPtrToValuePtr<int32>(Params) = StackCount;
		}
		Item->ProcessEvent(Function, Params);
		int32 Result = 0;
		if (const FIntProperty* ReturnParam = CastField<FIntProperty>(Function->GetReturnProperty()))
		{
			Result = *ReturnParam->ContainerPtrToValuePtr<int32>(Params);
		}
		for (TFieldIterator<FProperty> It(Function); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			It->DestroyValue_InContainer(Params);
		}
		return Result;
	}

	/** Starting value of a stat in the item definition's SetStats fragment (InitialItemStats); 0 if it has none. */
	static int32 GetInitialStat(UObject* Item, const FGameplayTag& Tag)
	{
		const FClassProperty* DefinitionProp = CastField<FClassProperty>(Item->GetClass()->FindPropertyByName(TEXT("ItemDef")));
		const UClass* DefinitionClass = DefinitionProp ? Cast<UClass>(DefinitionProp->GetObjectPropertyValue_InContainer(Item)) : nullptr;
		const UObject* Definition = DefinitionClass ? DefinitionClass->GetDefaultObject() : nullptr;
		const FArrayProperty* FragmentsProp = Definition ? CastField<FArrayProperty>(Definition->GetClass()->FindPropertyByName(TEXT("Fragments"))) : nullptr;
		const FObjectPropertyBase* FragmentProp = FragmentsProp ? CastField<FObjectPropertyBase>(FragmentsProp->Inner) : nullptr;
		if (FragmentProp == nullptr)
		{
			return 0;
		}
		FScriptArrayHelper Fragments(FragmentsProp, FragmentsProp->ContainerPtrToValuePtr<void>(Definition));
		for (int32 Index = 0; Index < Fragments.Num(); ++Index)
		{
			const UObject* Fragment = FragmentProp->GetObjectPropertyValue(Fragments.GetRawPtr(Index));
			const FMapProperty* StatsProp = Fragment ? CastField<FMapProperty>(Fragment->GetClass()->FindPropertyByName(TEXT("InitialItemStats"))) : nullptr;
			if (StatsProp == nullptr)
			{
				continue;
			}
			FScriptMapHelper Stats(StatsProp, StatsProp->ContainerPtrToValuePtr<void>(Fragment));
			for (FScriptMapHelper::FIterator It(Stats); It; ++It)
			{
				if (*reinterpret_cast<const FGameplayTag*>(Stats.GetKeyPtr(It)) == Tag)
				{
					return *reinterpret_cast<const int32*>(Stats.GetValuePtr(It));
				}
			}
		}
		return 0;
	}
}

UForestOpsRegenComponent::UForestOpsRegenComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.25f;
}

void UForestOpsRegenComponent::BeginPlay()
{
	Super::BeginPlay();

	if (ULyraHealthComponent* Health = ULyraHealthComponent::FindHealthComponent(GetOwner()))
	{
		HealthComponent = Health;
		Health->OnHealthChanged.AddDynamic(this, &ThisClass::HandleHealthChanged);
	}
	// Health and inventory stats are server state (replicated to clients).
	SetComponentTickEnabled(GetOwner() != nullptr && GetOwner()->HasAuthority());
}

void UForestOpsRegenComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (ULyraHealthComponent* Health = HealthComponent.Get())
	{
		Health->OnHealthChanged.RemoveDynamic(this, &ThisClass::HandleHealthChanged);
	}
	Super::EndPlay(EndPlayReason);
}

void UForestOpsRegenComponent::HandleHealthChanged(ULyraHealthComponent* InHealthComponent, float OldValue, float NewValue, AActor* Instigator)
{
	if (NewValue < OldValue)
	{
		LastDamageTime = GetWorld()->GetTimeSeconds();
	}
}

bool UForestOpsRegenComponent::IsHumanPlayer() const
{
	const APawn* Pawn = Cast<APawn>(GetOwner());
	return Pawn != nullptr && Pawn->IsPlayerControlled();
}

void UForestOpsRegenComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	const ULyraHealthComponent* Health = HealthComponent.Get();
	if (Health == nullptr || Health->IsDeadOrDying())
	{
		return;
	}
	const bool bHumanPlayer = IsHumanPlayer();
	if (bHumanPlayer)
	{
		TickHealth(DeltaTime);
	}
	if (bHumanPlayer || bAmmoRegenForBots)
	{
		TickAmmo(DeltaTime);
	}
}

void UForestOpsRegenComponent::TickHealth(float DeltaTime)
{
	ULyraHealthComponent* Health = HealthComponent.Get();
	UAbilitySystemComponent* AbilitySystem = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(GetOwner());
	if (Health == nullptr || AbilitySystem == nullptr || !AbilitySystem->HasAttributeSetForAttribute(ULyraHealthSet::GetHealthAttribute()))
	{
		return;	// ability system not initialised for this pawn yet
	}
	const float MaxHealth = Health->GetMaxHealth();
	if (MaxHealth <= 0.f)
	{
		return;
	}
	if (PlayerMaxHealth > 0.f && !FMath::IsNearlyEqual(MaxHealth, PlayerMaxHealth))
	{
		const float OldHealth = Health->GetHealth();
		const bool bWasFull = OldHealth >= MaxHealth - KINDA_SMALL_NUMBER;
		AbilitySystem->ApplyModToAttribute(ULyraHealthSet::GetMaxHealthAttribute(), EGameplayModOp::Override, PlayerMaxHealth);
		if (bWasFull)
		{
			AbilitySystem->ApplyModToAttribute(ULyraHealthSet::GetHealthAttribute(), EGameplayModOp::Override, PlayerMaxHealth);
		}
		// Attribute base changes do not go through ULyraHealthSet::PostGameplayEffectExecute, which is where Lyra
		// broadcasts them on the server: tell the health component's listeners (HUD bar, nameplate, feedback) here.
		// A soldier who was at full health is still at full health, not healed: broadcast no change, as Lyra does at
		// spawn, or the HUD bar (scaled to max health) would play 100 -> 200 as a heal from half a bar.
		const float NewHealth = Health->GetHealth();
		Health->OnMaxHealthChanged.Broadcast(Health, MaxHealth, Health->GetMaxHealth(), nullptr);
		Health->OnHealthChanged.Broadcast(Health, bWasFull ? NewHealth : OldHealth, NewHealth, nullptr);
		UE_LOG(LogForestOpsRegen, Log, TEXT("%s: player max health %.0f -> %.0f (health %.0f)"), *GetNameSafe(GetOwner()), MaxHealth, PlayerMaxHealth, Health->GetHealth());
		return;
	}
	const float Missing = MaxHealth - Health->GetHealth();
	if (HealthRegenPerSecond <= 0.f || Missing <= 0.f || GetWorld()->GetTimeSeconds() - LastDamageTime < HealthRegenDelay)
	{
		PendingHeal = 0.f;
		return;
	}
	PendingHeal += HealthRegenPerSecond * DeltaTime;
	const float Amount = FMath::Min(PendingHeal, Missing);
	// Straight onto Health: Lyra's heal effect (GE_Heal_SetByCaller) would play GameplayCue.Character.Heal at every
	// step, and ApplyModToAttribute on the Healing meta attribute only changes that attribute's base value (Lyra moves
	// Healing into Health in PostGameplayEffectExecute, which a base change skips). The health set clamps to max.
	const float OldHealth = Health->GetHealth();
	AbilitySystem->ApplyModToAttribute(ULyraHealthSet::GetHealthAttribute(), EGameplayModOp::Additive, Amount);
	PendingHeal -= Amount;
	Health->OnHealthChanged.Broadcast(Health, OldHealth, Health->GetHealth(), nullptr);
}

void UForestOpsRegenComponent::TickAmmo(float DeltaTime)
{
	if (AmmoRefillSeconds <= 0.f)
	{
		return;
	}
	const APawn* Pawn = Cast<APawn>(GetOwner());
	const AController* Controller = Pawn ? Pawn->GetController() : nullptr;
	const ULyraInventoryManagerComponent* Inventory = Controller ? Controller->FindComponentByClass<ULyraInventoryManagerComponent>() : nullptr;
	if (Inventory == nullptr)
	{
		return;
	}
	if (!SpareAmmoTag.IsValid())
	{
		SpareAmmoTag = FGameplayTag::RequestGameplayTag(TEXT("Lyra.ShooterGame.Weapon.SpareAmmo"), false);	// ShooterCore tag
		if (!SpareAmmoTag.IsValid())
		{
			return;
		}
	}
	for (ULyraInventoryItemInstance* ItemInstance : Inventory->GetAllItems())
	{
		UObject* Item = ItemInstance;
		const int32 StartingSpare = Item ? ForestOpsRegen::GetInitialStat(Item, SpareAmmoTag) : 0;
		if (StartingSpare <= 0)
		{
			continue;	// not a weapon with spare ammo
		}
		const int32 Spare = ForestOpsRegen::CallStatFunction(Item, TEXT("GetStatTagStackCount"), SpareAmmoTag);
		float& Pending = PendingAmmo.FindOrAdd(FObjectKey(Item));
		if (Spare >= StartingSpare)
		{
			Pending = 0.f;
			continue;
		}
		Pending += float(StartingSpare) / AmmoRefillSeconds * DeltaTime;
		const int32 Add = FMath::Min(FMath::FloorToInt32(Pending), StartingSpare - Spare);
		if (Add > 0)
		{
			ForestOpsRegen::CallStatFunction(Item, TEXT("AddStatTagStack"), SpareAmmoTag, Add);
			Pending -= float(Add);
		}
	}
}
