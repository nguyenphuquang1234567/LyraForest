// LyraForest: runtime code for the ForestOps game feature (forest 6v6 team deathmatch).

using UnrealBuildTool;

public class ForestOpsRuntime : ModuleRules
{
	public ForestOpsRuntime(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = ModuleRules.PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(
			new string[]
			{
				"Core",
				"LyraGame",
				"ModularGameplay",
				"GameplayTags",
			});

		PrivateDependencyModuleNames.AddRange(
			new string[]
			{
				"CoreUObject",
				"Engine",
				"AIModule",
				"NavigationSystem",
				"GameplayTasks",
				"GameplayAbilities",
				"AnimationCore",
				"EnhancedInput",
				"UMG",
				"Slate",
				"SlateCore",
				"ApplicationCore",
				"Niagara",
				"PhysicsCore",
			});
	}
}
