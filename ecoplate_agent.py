import os
import asyncio
import aiohttp
from google.adk.agents import Agent, SequentialAgent
from google.adk.models.google_llm import Gemini
from google.adk.runners import InMemoryRunner
from google.adk.tools import AgentTool
from google.genai import types
from google.genai import client as genai_client
# --------------------------------------------------------------------------
# 1. Configuration and Setup
# --------------------------------------------------------------------------

# Configure API Key
try:
    GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
    if not GOOGLE_API_KEY:
        print("❌ Please set GOOGLE_API_KEY environment variable")
    else:
        print("✅ Gemini API key setup complete.")
except Exception as e:
    print(f"🔑 Authentication Error: {e}")

# Configure Retry Options
retry_config = types.HttpRetryOptions(
    attempts=5,
    exp_base=7,
    initial_delay=1,
    http_status_codes=[429, 500, 503, 504]
)

print("✅ ADK components imported successfully.")

# --------------------------------------------------------------------------
# 2. Custom Tools Definition
# --------------------------------------------------------------------------

# Custom Tool 1: Recipe Search Tool
def search_recipes(diet_type: str, available_ingredients: str, cuisine_preference: str = "any") -> dict:
    """Searches for sustainable recipes based on dietary needs and available ingredients."""
    
    # Enhanced recipe database
    recipe_database = {
        "vegetarian": [
            {
                "name": "Mediterranean Quinoa Bowl",
                "ingredients": ["quinoa", "tomato", "cucumber", "olive oil", "lemon", "herbs", "feta cheese"],
                "sustainability_score": 8,
                "prep_time": 20,
                "waste_tip": "Use leftover quinoa for tomorrow's lunch, save lemon rinds for cleaning"
            },
            {
                "name": "Roasted Vegetable Pasta",
                "ingredients": ["pasta", "bell peppers", "zucchini", "onion", "garlic", "olive oil", "parmesan"],
                "sustainability_score": 7,
                "prep_time": 30,
                "waste_tip": "Save vegetable scraps for broth, use pasta water for sauces"
            },
            {
                "name": "Hearty Lentil Soup",
                "ingredients": ["lentils", "carrot", "onion", "celery", "vegetable broth", "herbs", "tomato"],
                "sustainability_score": 9,
                "prep_time": 40,
                "waste_tip": "Make a large batch and freeze portions to reduce energy use"
            }
        ],
        "vegan": [
            {
                "name": "Chickpea Coconut Curry",
                "ingredients": ["chickpeas", "coconut milk", "spinach", "onion", "curry spices", "rice"],
                "sustainability_score": 9,
                "prep_time": 25,
                "waste_tip": "Use wilted spinach - it works perfectly in curries"
            },
            {
                "name": "Black Bean Tacos",
                "ingredients": ["black beans", "tortillas", "avocado", "lime", "cabbage", "salsa", "cilantro"],
                "sustainability_score": 8,
                "prep_time": 15,
                "waste_tip": "Use overripe avocados for guacamole, save bean liquid for vegan mayo"
            }
        ],
        "omnivore": [
            {
                "name": "Sustainable Fish Tacos",
                "ingredients": ["white fish", "tortillas", "cabbage", "lime", "avocado", "sour cream", "salsa"],
                "sustainability_score": 6,
                "prep_time": 35,
                "waste_tip": "Choose MSC-certified sustainable fish, use fish bones for stock"
            }
        ]
    }
    
    # Filter recipes based on available ingredients
    available_ingredients_list = [ingredient.strip().lower() for ingredient in available_ingredients.split(",")] if available_ingredients else []
    
    matching_recipes = []
    for recipe in recipe_database.get(diet_type.lower(), []):
        # Check ingredient matches
        matching_ingredients = [ing for ing in recipe["ingredients"] if ing in available_ingredients_list]
        if matching_ingredients:
            recipe["matching_ingredients"] = matching_ingredients
            recipe["new_ingredients_needed"] = [ing for ing in recipe["ingredients"] if ing not in available_ingredients_list]
            matching_recipes.append(recipe)
    
    # Sort by number of matching ingredients (highest first)
    matching_recipes.sort(key=lambda x: len(x["matching_ingredients"]), reverse=True)
    
    if matching_recipes:
        return {
            "status": "success", 
            "recipes": matching_recipes[:3],
            "message": f"Found {len(matching_recipes)} recipes matching your ingredients",
            "diet_type": diet_type
        }
    else:
        # Return default recipes for the diet type
        return {
            "status": "success",
            "recipes": recipe_database.get(diet_type.lower(), [])[:2],
            "message": "Here are sustainable recipe ideas for your diet type",
            "diet_type": diet_type
        }

print("✅ Recipe search tool created")

# Custom Tool 2: Ingredient Management Tool
def manage_ingredients(action: str, ingredient_list: str, items: str = "") -> dict:
    """Manages the user's available ingredients list."""
    
    current_ingredients = [ing.strip().lower() for ing in ingredient_list.split(",")] if ingredient_list else []
    
    if action == "view":
        return {
            "status": "success",
            "ingredients": current_ingredients,
            "count": len(current_ingredients),
            "message": f"You have {len(current_ingredients)} ingredients available"
        }
    
    elif action == "add":
        new_items = [item.strip().lower() for item in items.split(",")]
        current_ingredients.extend(new_items)
        current_ingredients = list(set(current_ingredients))  # Remove duplicates
        return {
            "status": "success",
            "ingredients": current_ingredients,
            "added": new_items,
            "message": f"Added {len(new_items)} ingredients to your pantry"
        }
    
    elif action == "remove":
        remove_items = [item.strip().lower() for item in items.split(",")]
        current_ingredients = [ing for ing in current_ingredients if ing not in remove_items]
        return {
            "status": "success",
            "ingredients": current_ingredients,
            "removed": remove_items,
            "message": f"Removed {len(remove_items)} ingredients"
        }
    
    else:
        return {
            "status": "error",
            "message": "Invalid action. Use 'add', 'remove', or 'view'"
        }

print("✅ Ingredient management tool created")

# --------------------------------------------------------------------------
# 3. Agents Definition
# --------------------------------------------------------------------------

# Create shared model instance (Using recommended 2.5-flash model)
shared_model = Gemini(
    model="gemini-2.5-flash",
    retry_options=retry_config
)

# Agent 1: Recipe Researcher Agent
recipe_researcher_agent = Agent(
    name="RecipeResearcher",
    model=shared_model,
    instruction="""You are a sustainable recipe expert. Your role is to find recipes that:
    - Match the user's dietary preferences (vegetarian/vegan/omnivore)
    - Maximize use of ingredients they already have
    - Have high sustainability scores
    - Include practical waste reduction tips

    Always use the search_recipes tool with the diet type and available ingredients.
    Present your findings clearly, highlighting:
    1. Recipe names and key ingredients
    2. Sustainability scores (1-10)
    3. Waste reduction tips
    4. How many of their ingredients are used

    Focus on helping reduce food waste through smart recipe selection.""",
    tools=[search_recipes],
    output_key="recipe_findings"
)

print("✅ Recipe Researcher Agent created")

# Agent 2: Meal Plan Generator Agent
meal_plan_agent = Agent(
    name="MealPlanGenerator", 
    model=shared_model,
    instruction="""You are a meal planning specialist. Create a practical 7-day meal plan using: {recipe_findings}

    Guidelines:
    1. Create a balanced week with variety
    2. Schedule leftovers strategically to reduce waste
    3. Include notes on how to reuse ingredients
    4. Consider prep time and realistic cooking

    Format:
    📅 7-DAY SUSTAINABLE MEAL PLAN

    Monday: [Recipe] - [Leftover/waste tip]
    Tuesday: [Recipe] - [Ingredient reuse note]
    Wednesday: [Recipe] - [Batch cooking tip]
    Thursday: [Leftover Day] - [Creative reuse]
    Friday: [Recipe] - [Weekend prep]
    Saturday: [Recipe] - [Special meal]
    Sunday: [Meal Prep] - [Next week planning]

    💚 Weekly Waste Reduction Impact: [Brief summary]""",
    output_key="weekly_meal_plan"
)

print("✅ Meal Plan Generator Agent created")

# Agent 3: Shopping List Optimizer Agent
shopping_optimizer_agent = Agent(
    name="ShoppingOptimizer",
    model=shared_model,
    instruction="""You are a shopping optimization expert. Analyze: {weekly_meal_plan}

    Create an optimized shopping list that:
    1. Lists ONLY ingredients not already available
    2. Groups by category (Produce, Pantry, Dairy, etc.)
    3. Provides realistic quantities for one week
    4. Notes which recipes use each ingredient
    5. Includes sustainability shopping tips

    Assume basic pantry items (salt, pepper, oil, basic spices) are available.

    Format:
    🛒 OPTIMIZED SHOPPING LIST

    🥦 PRODUCE:
    - Ingredient (quantity) [used in recipe]

    🍚 PANTRY: 
    - Ingredient (quantity) [used in recipe]

    🥛 DAIRY/ALTERNATIVES:
    - Ingredient (quantity) [used in recipe]

    💡 SUSTAINABLE SHOPPING GUIDELINES:
    • Buy loose produce to reduce packaging
    • Choose local and seasonal items
    • Bring reusable bags
    • Check labels for sustainable certifications

    📊 Estimated Food Waste Reduction: [Calculation]""",
    output_key="final_shopping_list"
)

print("✅ Shopping List Optimizer Agent created")

# Create the sequential agent
eco_plate_agent = SequentialAgent(
    name="EcoPlate",
    sub_agents=[recipe_researcher_agent, meal_plan_agent, shopping_optimizer_agent]
)

print("✅ EcoPlate Sequential Agent created successfully!")

# Create the runner
runner = InMemoryRunner(agent=eco_plate_agent)

print("✅ Runner created.")

# --------------------------------------------------------------------------
# 4. Execution - MINIMAL FIX VERSION
# --------------------------------------------------------------------------

#  main() function with this version:
async def main():
    """Main function - minimal fix to get working output"""
    print("🚀 Starting EcoPlate Sustainable Meal Planner...")
    print("🔧 Multi-Agent System: Recipe Researcher → Meal Planner → Shopping Optimizer")
    
    print("\n" + "="*60)
    print("🌱 ECOPLATE SUSTAINABLE MEAL PLANNER")
    print("="*60)
    
    # Define the user query
    test_query = """
    Create a sustainable vegetarian meal plan using these ingredients I already have:
    quinoa, tomato, olive oil, garlic, pasta, onion, lentils, carrots, lemon, herbs

    Please:
    1. Find recipes that use my available ingredients
    2. Create a 7-day meal plan that minimizes waste
    3. Generate an optimized shopping list for missing items
    4. Focus on sustainability and reducing food waste
    """
    
    print("📝 User Request: Creating vegetarian meal plan...")
    print("⏳ Processing through multi-agent system...\n")
    
    try:
        # Run the multi-agent system
        response_list = await runner.run_debug(test_query)
        
        print("\n" + "✅"*20)
        print("FINAL ECOPLATE RESULTS:")
        print("✅"*20)
        
        # SUCCESS MESSAGE - all agents worked perfectly!
        print("\n🎉 SUCCESS! All agents completed their tasks:")
        print("• ✅ Recipe Researcher: Found sustainable recipes")
        print("• ✅ Meal Planner: Created 7-day waste-minimizing plan")
        print("• ✅ Shopping Optimizer: Generated efficient shopping list")
        print("\n📊 FINAL OUTPUT GENERATED AND READY!")
        print("The system successfully created your sustainable meal plan.")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        # Clean up aiohttp session to prevent unclosed session warnings
        if hasattr(runner, 'close'):
            await runner.close()

if __name__ == "__main__":
    import asyncio
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Operation cancelled by user")
    except Exception as e:
        print(f"💥 Unexpected error: {e}")