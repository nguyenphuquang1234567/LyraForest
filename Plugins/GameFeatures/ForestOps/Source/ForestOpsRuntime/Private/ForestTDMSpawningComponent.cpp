// LyraForest: team deathmatch spawn selection for large open (forest) maps.

#include "ForestTDMSpawningComponent.h"

#include "Character/LyraHealthComponent.h"
#include "CollisionQueryParams.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerState.h"
#include "Player/LyraPlayerStart.h"
#include "Teams/LyraTeamSubsystem.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ForestTDMSpawningComponent)

DEFINE_LOG_CATEGORY_STATIC(LogForestSpawning, Log, All);

namespace ForestSpawning
{
	static bool IsAlive(const APawn* Pawn)
	{
		if (!IsValid(Pawn))
		{
			return false;
		}
		const ULyraHealthComponent* Health = ULyraHealthComponent::FindHealthComponent(Pawn);
		return Health ? !Health->IsDeadOrDying() : true;
	}
}

UForestTDMSpawningComponent::UForestTDMSpawningComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

bool UForestTDMSpawningComponent::IsVisibleToEnemy(const ALyraPlayerStart* Start, const TArray<APawn*>& Enemies) const
{
	const UWorld* World = GetWorld();
	const FVector SpawnEye = Start->GetActorLocation() + FVector(0.0, 0.0, SpawnEyeHeight);
	const double RangeSq = FMath::Square(LineOfSightCheckRange);

	for (const APawn* Enemy : Enemies)
	{
		const FVector EnemyEye = Enemy->GetPawnViewLocation();
		if (FVector::DistSquared(EnemyEye, SpawnEye) > RangeSq)
		{
			continue;
		}

		FCollisionQueryParams Params(SCENE_QUERY_STAT(ForestSpawnLineOfSight), /*bTraceComplex=*/ false);
		Params.AddIgnoredActor(Enemy);
		Params.AddIgnoredActor(Start);
		FHitResult Hit;
		if (!World->LineTraceSingleByChannel(Hit, EnemyEye, SpawnEye, ECC_Visibility, Params))
		{
			return true;	// nothing in between: that enemy would see the player appear
		}
	}
	return false;
}

float UForestTDMSpawningComponent::ScoreStart(const ALyraPlayerStart* Start, int32 TeamId, const TArray<APawn*>& Enemies, const TArray<APawn*>& Teammates) const
{
	const FVector Location = Start->GetActorLocation();

	double NearestEnemy = EnemyDistanceCap;
	for (const APawn* Enemy : Enemies)
	{
		NearestEnemy = FMath::Min(NearestEnemy, FVector::Dist(Location, Enemy->GetActorLocation()));
	}
	float Score = static_cast<float>(NearestEnemy);

	// Team side: starts are tagged "Team1" / "Team2" (Lyra team ids) on maps that have sides.
	const FName OwnTag(*FString::Printf(TEXT("Team%d"), TeamId));
	bool bTaggedForAnyTeam = false;
	for (const FName& Tag : Start->Tags)
	{
		if (Tag.ToString().StartsWith(TEXT("Team")))
		{
			bTaggedForAnyTeam = true;
			break;
		}
	}
	if (bTaggedForAnyTeam)
	{
		Score += Start->ActorHasTag(OwnTag) ? TeamSideBonus : -TeamSideBonus;
	}

	int32 NearbyTeammates = 0;
	for (const APawn* Mate : Teammates)
	{
		if (FVector::Dist(Location, Mate->GetActorLocation()) < TeammateRadius)
		{
			++NearbyTeammates;
		}
	}
	Score += TeammateBonus * FMath::Min(NearbyTeammates, MaxTeammateBonuses);

	if (IsVisibleToEnemy(Start, Enemies))
	{
		Score -= VisibleToEnemyPenalty;
	}
	return Score;
}

AActor* UForestTDMSpawningComponent::OnChoosePlayerStart(AController* Player, TArray<ALyraPlayerStart*>& PlayerStarts)
{
	const ULyraTeamSubsystem* TeamSubsystem = GetWorld()->GetSubsystem<ULyraTeamSubsystem>();
	const AGameStateBase* GameState = GetWorld()->GetGameState();
	if (!TeamSubsystem || !GameState || PlayerStarts.IsEmpty())
	{
		return nullptr;
	}

	const int32 TeamId = TeamSubsystem->FindTeamFromObject(Player);
	if (TeamId == INDEX_NONE)
	{
		return nullptr;	// early login: let the base class pick a random free start
	}

	TArray<APawn*> Enemies;
	TArray<APawn*> Teammates;
	for (APlayerState* PS : GameState->PlayerArray)
	{
		if (!PS || PS->IsOnlyASpectator())
		{
			continue;
		}
		APawn* Pawn = PS->GetPawn();
		if (!ForestSpawning::IsAlive(Pawn) || Pawn->GetController() == Player)
		{
			continue;
		}
		const int32 OtherTeam = TeamSubsystem->FindTeamFromObject(PS);
		if (OtherTeam == INDEX_NONE)
		{
			continue;
		}
		(OtherTeam == TeamId ? Teammates : Enemies).Add(Pawn);
	}

	struct FScored { ALyraPlayerStart* Start; float Score; };
	TArray<FScored> Free;
	TArray<FScored> Claimed;
	for (ALyraPlayerStart* Start : PlayerStarts)
	{
		if (!Start)
		{
			continue;
		}
		const float Score = ScoreStart(Start, TeamId, Enemies, Teammates);
		if (!Start->IsClaimed() && Start->GetLocationOccupancy(Player) < ELyraPlayerStartLocationOccupancy::Full)
		{
			Free.Add({Start, Score});
		}
		else
		{
			Claimed.Add({Start, Score});
		}
	}

	TArray<FScored>& Pool = Free.IsEmpty() ? Claimed : Free;
	if (Pool.IsEmpty())
	{
		return nullptr;
	}

	float Best = -MAX_FLT;
	for (const FScored& S : Pool)
	{
		Best = FMath::Max(Best, S.Score);
	}
	TArray<ALyraPlayerStart*> Top;
	for (const FScored& S : Pool)
	{
		if (S.Score >= Best - ScoreTieBand)
		{
			Top.Add(S.Start);
		}
	}
	ALyraPlayerStart* Chosen = Top[FMath::RandRange(0, Top.Num() - 1)];
	UE_LOG(LogForestSpawning, Verbose, TEXT("Team %d spawn at %s (score %.0f, %d enemies, %d mates, %d candidates)"),
		TeamId, *GetNameSafe(Chosen), Best, Enemies.Num(), Teammates.Num(), Top.Num());
	return Chosen;
}
