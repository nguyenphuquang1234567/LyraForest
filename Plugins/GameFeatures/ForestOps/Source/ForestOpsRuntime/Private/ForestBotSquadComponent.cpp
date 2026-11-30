// LyraForest: lane assignment for bots on maps with authored lanes.

#include "ForestBotSquadComponent.h"

#include "AIController.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "NavigationSystem.h"
#include "GameFramework/Controller.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/Pawn.h"
#include "Teams/LyraTeamSubsystem.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestBotSquadComponent)

DEFINE_LOG_CATEGORY_STATIC(LogForestSquad, Log, All);

UForestBotSquadComponent::UForestBotSquadComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetIsReplicatedByDefault(false);
}

UForestBotSquadComponent* UForestBotSquadComponent::Find(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	const AGameStateBase* GameState = World ? World->GetGameState() : nullptr;
	return GameState ? GameState->FindComponentByClass<UForestBotSquadComponent>() : nullptr;
}

void UForestBotSquadComponent::BeginPlay()
{
	Super::BeginPlay();
	GatherLanes();
}

void UForestBotSquadComponent::GatherLanes()
{
	Lanes.Reset();
	RoamPoints.Reset();
	TMap<FName, TMap<int32, FVector>> ByLane;
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		const AActor* Actor = *It;
		if (Actor->ActorHasTag(TEXT("ForestRoam")))
		{
			RoamPoints.Add(Actor->GetActorLocation());
			continue;
		}
		if (!Actor->ActorHasTag(TEXT("ForestLane")) || Actor->Tags.Num() < 3)
		{
			continue;
		}
		const FName LaneName = Actor->Tags[1];
		const int32 Index = FCString::Atoi(*Actor->Tags[2].ToString());
		ByLane.FindOrAdd(LaneName).Add(Index, Actor->GetActorLocation());
	}
	for (TPair<FName, TMap<int32, FVector>>& Pair : ByLane)
	{
		Pair.Value.KeySort([](int32 A, int32 B) { return A < B; });
		FForestLane& Lane = Lanes.AddDefaulted_GetRef();
		Lane.Name = Pair.Key;
		for (const TPair<int32, FVector>& P : Pair.Value)
		{
			Lane.Points.Add(P.Value);
		}
	}
	UE_LOG(LogForestSquad, Log, TEXT("Forest lanes: %d, roam areas: %d"), Lanes.Num(), RoamPoints.Num());
}

int32 UForestBotSquadComponent::GetLaneForBot(AController* Bot, int32 TeamId)
{
	if (const int32* Existing = Assignments.Find(Bot))
	{
		return *Existing;
	}
	int32& Next = NextLaneByTeam.FindOrAdd(TeamId);
	int32 LaneIndex = INDEX_NONE;
	for (int32 Attempt = 0; Attempt < LaneOrder.Num() && LaneIndex == INDEX_NONE; ++Attempt)
	{
		const FName Wanted = LaneOrder[(Next + Attempt) % LaneOrder.Num()];
		LaneIndex = Lanes.IndexOfByPredicate([&](const FForestLane& L) { return L.Name == Wanted; });
	}
	++Next;
	if (LaneIndex == INDEX_NONE)
	{
		LaneIndex = FMath::RandRange(0, Lanes.Num() - 1);
	}
	Assignments.Add(Bot, LaneIndex);
	return LaneIndex;
}

bool UForestBotSquadComponent::GetNextLaneGoal(AController* Bot, FVector& OutGoal)
{
	APawn* Pawn = Bot ? Bot->GetPawn() : nullptr;
	const ULyraTeamSubsystem* Teams = GetWorld()->GetSubsystem<ULyraTeamSubsystem>();
	if (!Pawn || !Teams || Lanes.IsEmpty())
	{
		return false;
	}
	const int32 TeamId = Teams->FindTeamFromObject(Bot);
	const FForestLane& Lane = Lanes[GetLaneForBot(Bot, TeamId)];
	if (Lane.Points.IsEmpty())
	{
		return false;
	}
	const FVector Here = Pawn->GetActorLocation();
	const bool bForward = (TeamId != 1);	// team 2 walks from index 0, team 1 from the last waypoint

	// A new life starts on the lane; once the bot gets near the lane's end (the enemy spawn) it roams the map instead.
	FBotRoamState& State = RoamStates.FindOrAdd(Bot);
	if (State.Pawn.Get() != Pawn)
	{
		State = FBotRoamState();
		State.Pawn = Pawn;
	}
	const FVector& LaneEnd = bForward ? Lane.Points.Last() : Lane.Points[0];
	if (!State.bRoaming && !RoamPoints.IsEmpty() && FVector::Dist2D(Here, LaneEnd) < LaneEndRadius)
	{
		State.bRoaming = true;
	}
	if (State.bRoaming)
	{
		return GetRoamGoal(Bot, TeamId, State, Here, OutGoal);
	}

	// Progress along the lane = arc length of the closest point on the polyline (2D). The goal is the first waypoint at
	// least ReachRadius further along in the travel direction, so a bot that just passed a waypoint never turns back.
	TArray<double> Arc;
	Arc.Add(0.0);
	for (int32 i = 1; i < Lane.Points.Num(); ++i)
	{
		Arc.Add(Arc.Last() + FVector::Dist2D(Lane.Points[i - 1], Lane.Points[i]));
	}
	double BestDistSq = MAX_dbl;
	double Progress = 0.0;
	for (int32 i = 0; i + 1 < Lane.Points.Num(); ++i)
	{
		const FVector2D A(Lane.Points[i]), B(Lane.Points[i + 1]), P(Here);
		const FVector2D AB = B - A;
		const double LenSq = FMath::Max(AB.SizeSquared(), 1.0);
		const double T = FMath::Clamp(FVector2D::DotProduct(P - A, AB) / LenSq, 0.0, 1.0);
		const double DistSq = FVector2D::DistSquared(P, A + AB * T);
		if (DistSq < BestDistSq)
		{
			BestDistSq = DistSq;
			Progress = Arc[i] + T * FMath::Sqrt(LenSq);
		}
	}

	int32 Goal = bForward ? Lane.Points.Num() - 1 : 0;
	if (bForward)
	{
		for (int32 i = 0; i < Lane.Points.Num(); ++i)
		{
			if (Arc[i] > Progress + ReachRadius) { Goal = i; break; }
		}
	}
	else
	{
		for (int32 i = Lane.Points.Num() - 1; i >= 0; --i)
		{
			if (Arc[i] < Progress - ReachRadius) { Goal = i; break; }
		}
	}
	const FVector Jit(FMath::FRandRange(-Jitter, Jitter), FMath::FRandRange(-Jitter, Jitter), 0.0);
	OutGoal = Lane.Points[Goal] + Jit;
	return true;
}

bool UForestBotSquadComponent::GetRoamGoal(AController* Bot, int32 TeamId, FBotRoamState& State, const FVector& Here, FVector& OutGoal)
{
	const double Now = GetWorld()->GetTimeSeconds();

	// Keep walking to the current area until it is reached, or given up after RoamGiveUpSeconds
	if (State.RoamIndex != INDEX_NONE && FVector::Dist2D(Here, State.Target) > ReachRadius && Now - State.TargetSince < RoamGiveUpSeconds)
	{
		OutGoal = State.Target;
		return true;
	}

	UpdateSightings(TeamId);
	const TArray<FSighting>* Sightings = SightingsByTeam.Find(TeamId);
	const ULyraTeamSubsystem* Teams = GetWorld()->GetSubsystem<ULyraTeamSubsystem>();

	// Teammates already heading to each area
	TArray<int32> Claimed;
	Claimed.Init(0, RoamPoints.Num());
	for (const TPair<TWeakObjectPtr<AController>, FBotRoamState>& Pair : RoamStates)
	{
		const AController* Other = Pair.Key.Get();
		if (Other && Other != Bot && Pair.Value.bRoaming && RoamPoints.IsValidIndex(Pair.Value.RoamIndex)
			&& Teams && Teams->FindTeamFromObject(Other) == TeamId)
		{
			++Claimed[Pair.Value.RoamIndex];
		}
	}

	// Weighted pick: base 1, + SightingWeight near a recent sighting, x nearness (half at 150 m), / (1 + teammates going)
	TArray<double> Weights;
	Weights.Init(0.0, RoamPoints.Num());
	double Total = 0.0;
	for (int32 i = 0; i < RoamPoints.Num(); ++i)
	{
		const double Dist = FVector::Dist2D(Here, RoamPoints[i]);
		if (i == State.RoamIndex || Dist < MinRoamDistance)
		{
			continue;
		}
		double Weight = 1.0;
		if (Sightings)
		{
			for (const FSighting& Sighting : *Sightings)
			{
				if (FVector::Dist2D(Sighting.Location, RoamPoints[i]) < SightingRadius)
				{
					Weight += SightingWeight;
					break;
				}
			}
		}
		Weight *= 15000.0 / (15000.0 + Dist);
		Weight /= 1.0 + Claimed[i];
		Weights[i] = Weight;
		Total += Weight;
	}
	int32 Pick = INDEX_NONE;
	if (Total > 0.0)
	{
		double Roll = FMath::FRandRange(0.0, Total);
		for (int32 i = 0; i < Weights.Num() && Pick == INDEX_NONE; ++i)
		{
			if (Weights[i] > 0.0)
			{
				Roll -= Weights[i];
				if (Roll <= 0.0)
				{
					Pick = i;
				}
			}
		}
		for (int32 i = Weights.Num() - 1; i >= 0 && Pick == INDEX_NONE; --i)
		{
			if (Weights[i] > 0.0)
			{
				Pick = i;
			}
		}
	}
	if (Pick == INDEX_NONE)
	{
		Pick = FMath::RandRange(0, RoamPoints.Num() - 1);
	}

	// A spot around the area, on the navmesh so MoveTo can reach it
	FVector Target = RoamPoints[Pick] + FVector(FMath::FRandRange(-RoamJitter, RoamJitter), FMath::FRandRange(-RoamJitter, RoamJitter), 0.0);
	if (const UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()))
	{
		const FVector Extent(RoamJitter, RoamJitter, 1000.0);
		FNavLocation OnNav;
		if (Nav->ProjectPointToNavigation(Target, OnNav, Extent) || Nav->ProjectPointToNavigation(RoamPoints[Pick], OnNav, Extent))
		{
			Target = OnNav.Location;
		}
	}
	State.RoamIndex = Pick;
	State.Target = Target;
	State.TargetSince = Now;
	OutGoal = Target;
	return true;
}

void UForestBotSquadComponent::UpdateSightings(int32 TeamId)
{
	const ULyraTeamSubsystem* Teams = GetWorld()->GetSubsystem<ULyraTeamSubsystem>();
	if (!Teams)
	{
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	TArray<FSighting>& List = SightingsByTeam.FindOrAdd(TeamId);
	List.RemoveAll([&](const FSighting& Sighting) { return Now - Sighting.Time > SightingMemorySeconds; });

	// An enemy a teammate's bot is focused on (BTS_SetFocus: the target it sees) counts as a sighting
	for (const TPair<TWeakObjectPtr<AController>, FBotRoamState>& Pair : RoamStates)
	{
		const AAIController* AI = Cast<AAIController>(Pair.Key.Get());
		const AActor* Focus = AI ? AI->GetFocusActor() : nullptr;
		if (!Focus || Teams->FindTeamFromObject(AI) != TeamId)
		{
			continue;
		}
		const int32 FocusTeam = Teams->FindTeamFromObject(Focus);
		if (FocusTeam != INDEX_NONE && FocusTeam != TeamId)
		{
			FSighting& Sighting = List.AddDefaulted_GetRef();
			Sighting.Location = Focus->GetActorLocation();
			Sighting.Time = Now;
		}
	}
	if (List.Num() > 32)
	{
		List.RemoveAt(0, List.Num() - 32);
	}
}
