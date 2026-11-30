// LyraForest: lane assignment for bots on maps with authored lanes.

#pragma once

#include "Components/GameStateComponent.h"

#include "ForestBotSquadComponent.generated.h"

class AController;
class APawn;

/** One authored lane: waypoints ordered from team 2's base to team 1's base. */
USTRUCT()
struct FForestLane
{
	GENERATED_BODY()

	UPROPERTY()
	FName Name;

	UPROPERTY()
	TArray<FVector> Points;
};

/**
 * UForestBotSquadComponent
 *
 *	Game state component (server) that spreads each team's bots over the map's lanes so they do not all funnel down
 *	the shortest path, and hands out the next waypoint toward the enemy side.
 *	Lanes are authored as actors (e.g. TargetPoints) tagged: "ForestLane", <lane name>, <index> -- index 0 at team 2's
 *	base. Team 2 walks a lane upward, team 1 downward. Bots are dealt lanes round-robin in LaneOrder.
 *
 *	Every lane ends at the enemy spawn, so a bot that walked its whole lane used to stand there for the rest of the
 *	match and late-match bots piled up at one point. Once a bot comes within LaneEndRadius of its lane's end it roams
 *	instead: it walks to one of the map's roam areas (actors tagged "ForestRoam", authored away from both spawns),
 *	then to another, until it dies; the next life starts on its lane again. Areas near where a teammate's bot currently
 *	sees an enemy (its AI focus) weigh more, areas a teammate is already heading to weigh less, near ones a little more.
 */
UCLASS(Blueprintable, Meta = (BlueprintSpawnableComponent))
class UForestBotSquadComponent : public UGameStateComponent
{
	GENERATED_BODY()

public:

	UForestBotSquadComponent(const FObjectInitializer& ObjectInitializer);

	virtual void BeginPlay() override;

	/** Next waypoint ahead of Bot on its lane (with a little lateral jitter), or its roam target once it has walked the
	 *  lane to the end. False when the map has no lanes. */
	bool GetNextLaneGoal(AController* Bot, FVector& OutGoal);

	static UForestBotSquadComponent* Find(const UObject* WorldContext);

protected:

	void GatherLanes();
	int32 GetLaneForBot(AController* Bot, int32 TeamId);

	// Lane names in dealing order. Each bot gets the next one for its team.
	UPROPERTY(EditDefaultsOnly, Category = "Lanes")
	TArray<FName> LaneOrder = { TEXT("C"), TEXT("NE"), TEXT("SW") };

	// Waypoints closer than this (cm) to the bot count as reached.
	UPROPERTY(EditDefaultsOnly, Category = "Lanes")
	float ReachRadius = 600.0f;

	// Random lateral offset applied to a waypoint, cm.
	UPROPERTY(EditDefaultsOnly, Category = "Lanes")
	float Jitter = 300.0f;

	// A bot this close (cm) to the end of its lane (the enemy spawn) stops following the lane and roams.
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float LaneEndRadius = 4500.0f;

	// Random offset (cm) around a roam area, so bots heading to the same area do not stand on one spot.
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float RoamJitter = 700.0f;

	// Areas closer than this (cm) are not picked as the next roam target.
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float MinRoamDistance = 3000.0f;

	// A roam target not reached within this many seconds is given up (blocked path, endless fight on the way).
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float RoamGiveUpSeconds = 90.0f;

	// Enemy sightings by a teammate (its AI focus) are remembered this long (s) ...
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float SightingMemorySeconds = 30.0f;

	// ... and make areas within this distance (cm) of them more likely by this extra weight (base weight 1).
	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float SightingRadius = 4000.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Roam")
	float SightingWeight = 3.0f;

	UPROPERTY(Transient)
	TArray<FForestLane> Lanes;

	UPROPERTY(Transient)
	TArray<FVector> RoamPoints;

	// Lane index per bot controller.
	TMap<TWeakObjectPtr<AController>, int32> Assignments;
	TMap<int32, int32> NextLaneByTeam;

private:

	struct FBotRoamState
	{
		TWeakObjectPtr<APawn> Pawn;			// the life this state belongs to; a new pawn starts on the lane again
		bool bRoaming = false;
		int32 RoamIndex = INDEX_NONE;
		FVector Target = FVector::ZeroVector;
		double TargetSince = 0.0;
	};

	struct FSighting
	{
		FVector Location;
		double Time = 0.0;
	};

	bool GetRoamGoal(AController* Bot, int32 TeamId, FBotRoamState& State, const FVector& Here, FVector& OutGoal);
	void UpdateSightings(int32 TeamId);

	TMap<TWeakObjectPtr<AController>, FBotRoamState> RoamStates;
	TMap<int32, TArray<FSighting>> SightingsByTeam;
};
