// LyraForest: behaviour tree service tracking whether a bot should break off and take cover.

#include "BTService_ForestCombatState.h"

#include "AIController.h"
#include "BehaviorTree/BehaviorTree.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "BehaviorTree/Blackboard/BlackboardKeyType_Bool.h"
#include "BehaviorTree/Blackboard/BlackboardKeyType_Float.h"
#include "Character/LyraHealthComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(BTService_ForestCombatState)

namespace ForestCombatState
{
	struct FMemory
	{
		float LastHealth = -1.0f;
		double CoverUntil = 0.0;
		double CooldownUntil = 0.0;
	};
}

UBTService_ForestCombatState::UBTService_ForestCombatState(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	NodeName = TEXT("Forest: Combat State");
	Interval = 0.2f;
	RandomDeviation = 0.05f;
	NeedsCoverKey.AddBoolFilter(this, GET_MEMBER_NAME_CHECKED(UBTService_ForestCombatState, NeedsCoverKey));
	HealthKey.AddFloatFilter(this, GET_MEMBER_NAME_CHECKED(UBTService_ForestCombatState, HealthKey));
	HealthKey.AllowNoneAsValue(true);
}

void UBTService_ForestCombatState::InitializeFromAsset(UBehaviorTree& Asset)
{
	Super::InitializeFromAsset(Asset);
	if (const UBlackboardData* BB = GetBlackboardAsset())
	{
		NeedsCoverKey.ResolveSelectedKey(*BB);
		HealthKey.ResolveSelectedKey(*BB);
	}
}

uint16 UBTService_ForestCombatState::GetInstanceMemorySize() const
{
	return sizeof(ForestCombatState::FMemory);
}

void UBTService_ForestCombatState::InitializeMemory(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory, EBTMemoryInit::Type InitType) const
{
	// Not in OnBecomeRelevant: every time the tree loops, it restarts the services below its root composite. That
	// cleared the cooldown, so bots with low health asked for cover again right away and hardly ever left it.
	InitializeNodeMemory<ForestCombatState::FMemory>(NodeMemory, InitType);
}

void UBTService_ForestCombatState::TickNode(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory, float DeltaSeconds)
{
	Super::TickNode(OwnerComp, NodeMemory, DeltaSeconds);

	ForestCombatState::FMemory& Mem = *reinterpret_cast<ForestCombatState::FMemory*>(NodeMemory);
	const AAIController* Controller = OwnerComp.GetAIOwner();
	UBlackboardComponent* Blackboard = OwnerComp.GetBlackboardComponent();
	const APawn* Pawn = Controller ? Controller->GetPawn() : nullptr;
	const ULyraHealthComponent* Health = ULyraHealthComponent::FindHealthComponent(Pawn);
	if (!Blackboard || !Health)
	{
		return;
	}

	const double Now = OwnerComp.GetWorld()->GetTimeSeconds();
	const float HealthNow = Health->GetHealthNormalized();
	const bool bWasHit = (Mem.LastHealth >= 0.0f) && (HealthNow < Mem.LastHealth - KINDA_SMALL_NUMBER);
	if (HealthNow > Mem.LastHealth + 0.5f)
	{
		// respawned / healed to full: forget the old state
		Mem.CoverUntil = 0.0;
		Mem.CooldownUntil = 0.0;
	}
	Mem.LastHealth = HealthNow;

	if (Now >= Mem.CooldownUntil && !Health->IsDeadOrDying())
	{
		const bool bLow = HealthNow < LowHealth;
		const bool bFlinch = bWasHit && FMath::FRand() < CoverChanceOnHit;
		if (bLow || bFlinch)
		{
			Mem.CoverUntil = Now + CoverHoldTime;
			Mem.CooldownUntil = Now + CoverCooldown;
		}
	}

	Blackboard->SetValueAsBool(NeedsCoverKey.SelectedKeyName, Now < Mem.CoverUntil);
	if (HealthKey.SelectedKeyName != NAME_None)
	{
		Blackboard->SetValueAsFloat(HealthKey.SelectedKeyName, HealthNow);
	}
}

FString UBTService_ForestCombatState::GetStaticDescription() const
{
	return FString::Printf(TEXT("%s: cover %.1fs after a hit (p=%.2f) or below %.0f%% health, cooldown %.1fs"),
		*Super::GetStaticDescription(), CoverHoldTime, CoverChanceOnHit, LowHealth * 100.0f, CoverCooldown);
}
