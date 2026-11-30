// LyraForest: behaviour tree task writing the next lane waypoint for a bot.

#pragma once

#include "BehaviorTree/BTTaskNode.h"

#include "BTTask_ForestPickLaneGoal.generated.h"

/**
 * Asks the game state's UForestBotSquadComponent for the next waypoint on the bot's lane and stores it in a vector
 * key. Fails when the map has no lanes, so the tree can fall back to Lyra's own roaming.
 */
UCLASS(meta = (DisplayName = "Forest: Pick Lane Goal"))
class UBTTask_ForestPickLaneGoal : public UBTTaskNode
{
	GENERATED_BODY()

public:

	UBTTask_ForestPickLaneGoal(const FObjectInitializer& ObjectInitializer);

	virtual EBTNodeResult::Type ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory) override;
	virtual void InitializeFromAsset(UBehaviorTree& Asset) override;
	virtual FString GetStaticDescription() const override;

protected:

	UPROPERTY(EditAnywhere, Category = "Blackboard")
	FBlackboardKeySelector GoalKey;
};
