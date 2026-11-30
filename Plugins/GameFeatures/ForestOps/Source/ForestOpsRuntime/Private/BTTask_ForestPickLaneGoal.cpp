// LyraForest: behaviour tree task writing the next lane waypoint for a bot.

#include "BTTask_ForestPickLaneGoal.h"

#include "AIController.h"
#include "BehaviorTree/BehaviorTree.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "BehaviorTree/Blackboard/BlackboardKeyType_Vector.h"
#include "ForestBotSquadComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(BTTask_ForestPickLaneGoal)

UBTTask_ForestPickLaneGoal::UBTTask_ForestPickLaneGoal(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	NodeName = TEXT("Forest: Pick Lane Goal");
	GoalKey.AddVectorFilter(this, GET_MEMBER_NAME_CHECKED(UBTTask_ForestPickLaneGoal, GoalKey));
}

void UBTTask_ForestPickLaneGoal::InitializeFromAsset(UBehaviorTree& Asset)
{
	Super::InitializeFromAsset(Asset);
	if (const UBlackboardData* BB = GetBlackboardAsset())
	{
		GoalKey.ResolveSelectedKey(*BB);
	}
}

EBTNodeResult::Type UBTTask_ForestPickLaneGoal::ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory)
{
	AAIController* Controller = OwnerComp.GetAIOwner();
	UBlackboardComponent* Blackboard = OwnerComp.GetBlackboardComponent();
	UForestBotSquadComponent* Squad = UForestBotSquadComponent::Find(Controller);
	FVector Goal;
	if (!Controller || !Blackboard || !Squad || !Squad->GetNextLaneGoal(Controller, Goal))
	{
		return EBTNodeResult::Failed;
	}
	Blackboard->SetValueAsVector(GoalKey.SelectedKeyName, Goal);
	return EBTNodeResult::Succeeded;
}

FString UBTTask_ForestPickLaneGoal::GetStaticDescription() const
{
	return FString::Printf(TEXT("Next lane waypoint -> %s"), *GoalKey.SelectedKeyName.ToString());
}
