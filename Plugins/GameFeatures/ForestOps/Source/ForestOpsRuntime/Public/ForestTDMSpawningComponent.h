// LyraForest: team deathmatch spawn selection for large open (forest) maps.

#pragma once

#include "Player/LyraPlayerSpawningManagerComponent.h"

#include "ForestTDMSpawningComponent.generated.h"

class ALyraPlayerStart;
class APawn;

/**
 * UForestTDMSpawningComponent
 *
 *	Extends Lyra's spawning manager the same way ShooterCore's UTDM_PlayerSpawningManagmentComponent does, but scores
 *	every free start instead of taking the start farthest from *one* enemy (which can put a player beside another):
 *	  + distance to the NEAREST living enemy (capped at EnemyDistanceCap)
 *	  + TeamSideBonus when the start carries the actor tag "Team<Id>" of the player's team (- for the other team's)
 *	  + TeammateBonus for each living teammate within TeammateRadius (squads regroup), up to MaxTeammateBonuses
 *	  - VisibleToEnemyPenalty when a living enemy within LineOfSightCheckRange has a clear view of the start
 *	and picks at random among the starts scoring within ScoreTieBand of the best, so spawns are not predictable.
 *	Scores are in centimetre-equivalents. Server only (spawning is authority work).
 */
UCLASS()
class UForestTDMSpawningComponent : public ULyraPlayerSpawningManagerComponent
{
	GENERATED_BODY()

public:

	UForestTDMSpawningComponent(const FObjectInitializer& ObjectInitializer);

protected:

	virtual AActor* OnChoosePlayerStart(AController* Player, TArray<ALyraPlayerStart*>& PlayerStarts) override;

	float ScoreStart(const ALyraPlayerStart* Start, int32 TeamId, const TArray<APawn*>& Enemies, const TArray<APawn*>& Teammates) const;
	bool IsVisibleToEnemy(const ALyraPlayerStart* Start, const TArray<APawn*>& Enemies) const;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float EnemyDistanceCap = 6000.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float TeamSideBonus = 3500.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float TeammateRadius = 2500.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float TeammateBonus = 400.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	int32 MaxTeammateBonuses = 3;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float LineOfSightCheckRange = 9000.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float VisibleToEnemyPenalty = 8000.0f;

	// Height above the start's location used as the spawned player's eye point for the line-of-sight test.
	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float SpawnEyeHeight = 60.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Spawning")
	float ScoreTieBand = 350.0f;
};
