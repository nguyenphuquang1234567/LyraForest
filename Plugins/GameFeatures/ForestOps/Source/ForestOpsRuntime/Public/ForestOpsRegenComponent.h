// LyraForest: a tougher, self-healing player soldier and weapons whose spare ammo refills (2026-11-28).

#pragma once

#include "Components/ActorComponent.h"
#include "GameplayTagContainer.h"
#include "UObject/ObjectKey.h"

#include "ForestOpsRegenComponent.generated.h"

class ULyraHealthComponent;

/**
 * On every forest soldier (B_Hero_Forest), server side.
 *
 * Health, human players only (user: "make me tougher, and able to heal"): the player's max health becomes
 * PlayerMaxHealth (Lyra and the bots: 100). It is an attribute of the ability system on the player state, so it
 * survives respawns, and Lyra refills health to the max at every spawn. After HealthRegenDelay seconds without
 * damage, health regenerates at HealthRegenPerSecond. Both change the health set's base values (clamped by it) and
 * then broadcast the health component's OnMaxHealthChanged / OnHealthChanged, which Lyra only does itself for gameplay
 * effect executions - the HUD bar, nameplates and damage feedback follow. (Lyra's heal effect would play its heal cue
 * at every step; a mod on the Healing meta attribute never reaches Health.) Measured: max 200, bots 100.
 *
 * Ammo, every soldier (user: "can the 3 guns regenerate ammo"): the spare ammo of each weapon in the controller's
 * inventory refills to its starting amount (the weapon definition's SetStats fragment: 60 for the rifle and the
 * carbine, 30 for the marksman rifle) over AmmoRefillSeconds; the magazine is still filled by reloading. Bots too, so
 * they never run dry in a long match. Lyra's item instance and SetStats classes are not exported from LyraGame, so
 * their UFUNCTIONs and properties are reached through reflection.
 */
UCLASS(ClassGroup = (ForestOps), meta = (BlueprintSpawnableComponent))
class FORESTOPSRUNTIME_API UForestOpsRegenComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UForestOpsRegenComponent();

	/** Max health of a human player's soldier (Lyra's default, and the bots: 100). 0 = leave it. */
	UPROPERTY(EditAnywhere, Category = "Regen|Health", meta = (ClampMin = 0))
	float PlayerMaxHealth = 200.f;

	/** Seconds without taking damage before a human player's health starts to regenerate. */
	UPROPERTY(EditAnywhere, Category = "Regen|Health", meta = (ClampMin = 0))
	float HealthRegenDelay = 4.f;

	/** Health per second regenerated after the delay, up to max health. 0 = no regeneration. */
	UPROPERTY(EditAnywhere, Category = "Regen|Health", meta = (ClampMin = 0))
	float HealthRegenPerSecond = 25.f;

	/** Seconds over which a weapon's spare ammo refills from empty to its starting amount. 0 = no ammo regeneration. */
	UPROPERTY(EditAnywhere, Category = "Regen|Ammo", meta = (ClampMin = 0))
	float AmmoRefillSeconds = 20.f;

	/** Refill the bots' spare ammo too (otherwise human players only). */
	UPROPERTY(EditAnywhere, Category = "Regen|Ammo")
	bool bAmmoRegenForBots = true;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	UFUNCTION()
	void HandleHealthChanged(ULyraHealthComponent* InHealthComponent, float OldValue, float NewValue, AActor* Instigator);

	bool IsHumanPlayer() const;
	void TickHealth(float DeltaTime);
	void TickAmmo(float DeltaTime);

	TWeakObjectPtr<ULyraHealthComponent> HealthComponent;
	double LastDamageTime = -1000.0;
	float PendingHeal = 0.f;
	TMap<FObjectKey, float> PendingAmmo;
	FGameplayTag SpareAmmoTag;
};
