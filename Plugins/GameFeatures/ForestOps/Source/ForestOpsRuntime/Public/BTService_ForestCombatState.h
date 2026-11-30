// LyraForest: behaviour tree service tracking whether a bot should break off and take cover.

#pragma once

#include "BehaviorTree/BTService.h"

#include "BTService_ForestCombatState.generated.h"

/**
 * Watches the bot pawn's Lyra health and writes:
 *   NeedsCoverKey (bool)  - true for CoverHoldTime after the bot was hit (or while health is low), at most once per
 *                           CoverCooldown, so bots duck behind trunks/rocks under fire and then push again instead of
 *                           oscillating;
 *   HealthKey (float)     - normalised health, 0..1 (optional).
 */
UCLASS(meta = (DisplayName = "Forest: Combat State"))
class UBTService_ForestCombatState : public UBTService
{
	GENERATED_BODY()

public:

	UBTService_ForestCombatState(const FObjectInitializer& ObjectInitializer);

	virtual void InitializeFromAsset(UBehaviorTree& Asset) override;
	virtual uint16 GetInstanceMemorySize() const override;
	virtual void InitializeMemory(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory, EBTMemoryInit::Type InitType) const override;
	virtual FString GetStaticDescription() const override;

protected:

	virtual void TickNode(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory, float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, Category = "Blackboard")
	FBlackboardKeySelector NeedsCoverKey;

	UPROPERTY(EditAnywhere, Category = "Blackboard")
	FBlackboardKeySelector HealthKey;

	// Health fraction below which the bot seeks cover even when not currently being hit.
	UPROPERTY(EditAnywhere, Category = "Cover")
	float LowHealth = 0.4f;

	// How long a cover request stays up, seconds.
	UPROPERTY(EditAnywhere, Category = "Cover")
	float CoverHoldTime = 3.5f;

	// Minimum time between cover requests, seconds.
	UPROPERTY(EditAnywhere, Category = "Cover")
	float CoverCooldown = 7.0f;

	// Chance (0..1) that a hit makes the bot seek cover (otherwise it keeps fighting), for less predictable bots.
	UPROPERTY(EditAnywhere, Category = "Cover")
	float CoverChanceOnHit = 0.65f;
};
