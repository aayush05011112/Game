import random
import curses
import math
import time
import heapq
from collections import deque
from enum import Enum
from typing import List, Tuple, Dict, Optional, Set

# ==================== Game Constants ====================
SCREEN_WIDTH, SCREEN_HEIGHT = 80, 40
MAX_FLOORS = 10
PLAYER_MAX_HP = 100
INVENTORY_SIZE = 26  # a-z keys

# ==================== Core Game Classes ====================
class EntityType(Enum):
    PLAYER = "@"
    ENEMY = "E"
    ITEM = "!"
    STAIRS_DOWN = ">"
    STAIRS_UP = "<"
    WALL = "#"
    FLOOR = "."
    DOOR = "+"
    TERMINAL = "T"

class Faction(Enum):
    PLAYER = 0
    CORPORATION = 1
    SYNDICATE = 2
    NEUTRAL = 3

class Entity:
    """Base class for all game entities"""
    def __init__(self, x: int, y: int, char: str, color: int, 
                 name: str, blocks: bool = False, 
                 entity_type: EntityType = EntityType.ITEM):
        self.x, self.y = x, y
        self.char = char
        self.color = color
        self.name = name
        self.blocks = blocks
        self.type = entity_type
        self.faction = Faction.NEUTRAL

class Actor(Entity):
    """Living entities that can act"""
    def __init__(self, x: int, y: int, char: str, color: int, name: str, 
                 hp: int, attack: int, defense: int, ai_cls):
        super().__init__(x, y, char, color, name, blocks=True, 
                        entity_type=EntityType.ENEMY)
        self.max_hp = hp
        self.hp = hp
        self.attack = attack
        self.defense = defense
        self.ai = ai_cls(self)
        self.inventory = []
        self.equipment = {}
        self.faction = Faction.CORPORATION if random.random() > 0.5 else Faction.SYNDICATE

    def take_damage(self, amount: int) -> bool:
        """Returns True if entity died"""
        self.hp -= amount
        return self.hp <= 0

class Item(Entity):
    """Items that can be picked up and used"""
    def __init__(self, x: int, y: int, char: str, color: int, name: str, 
                 use_function=None, targeting=False, targeting_message=None, 
                 **kwargs):
        super().__init__(x, y, char, color, name)
        self.use_function = use_function
        self.targeting = targeting
        self.targeting_message = targeting_message
        self.equippable = kwargs.get('equippable', False)
        self.slot = kwargs.get('slot', None)
        self.attack_bonus = kwargs.get('attack_bonus', 0)
        self.defense_bonus = kwargs.get('defense_bonus', 0)

# ==================== AI Systems ====================
class AI:
    """Base AI class"""
    def __init__(self, owner):
        self.owner = owner
    
    def take_turn(self, game_map, entities):
        raise NotImplementedError()

class BasicMonsterAI(AI):
    """AI for basic melee enemies"""
    def take_turn(self, game_map, entities):
        player = entities[0]  # Player is always first
        dx, dy = player.x - self.owner.x, player.y - self.owner.y
        distance = math.sqrt(dx**2 + dy**2)
        
        if distance < 6:
            # Move toward player or attack if adjacent
            if distance >= 1.5:
                dx, dy = int(round(dx/distance)), int(round(dy/distance))
                self.owner.move(dx, dy, game_map, entities)
            elif player.hp > 0:
                self.attack(player)

    def attack(self, target):
        damage = max(0, self.owner.attack - target.defense)
        if damage > 0:
            target.take_damage(damage)
            return f"{self.owner.name} attacks {target.name} for {damage} damage!"
        return f"{self.owner.name} attacks but does no damage to {target.name}!"

class RangedAI(BasicMonsterAI):
    """AI for enemies with ranged attacks"""
    def take_turn(self, game_map, entities):
        player = entities[0]
        dx, dy = player.x - self.owner.x, player.y - self.owner.y
        distance = math.sqrt(dx**2 + dy**2)
        
        if distance < 8:
            if distance > 3:
                # Shoot projectile
                self.ranged_attack(dx, dy, game_map, entities)
            else:
                # Fall back to melee
                super().take_turn(game_map, entities)

    def ranged_attack(self, dx, dy, game_map, entities):
        # Simplified projectile path
        steps = max(abs(dx), abs(dy))
        x, y = self.owner.x, self.owner.y
        
        for _ in range(steps):
            x += 1 if dx > 0 else -1 if dx < 0 else 0
            y += 1 if dy > 0 else -1 if dy < 0 else 0
            
            if not game_map.walkable(x, y):
                break
                
            target = next((e for e in entities if e.x == x and e.y == y and e != self.owner), None)
            if target:
                damage = max(0, self.owner.attack - target.defense // 2)
                if damage > 0:
                    target.take_damage(damage)
                break

# ==================== Game Map & Procedural Generation ====================
class GameMap:
    """The game world map with procedural generation"""
    def __init__(self, width: int, height: int, dungeon_level: int = 1):
        self.width, self.height = width, height
        self.dungeon_level = dungeon_level
        self.tiles = self.initialize_tiles()
        self.generate_map()
        
    def initialize_tiles(self):
        return [[{'blocked': True, 'explored': False, 'block_sight': True} 
                for _ in range(self.height)] for _ in range(self.width)]
    
    def generate_map(self):
        """Generate dungeon using BSP trees and cellular automata"""
        # Create random rooms
        rooms = []
        num_rooms = 0
        
        for _ in range(20):  # Max attempts
            w = random.randint(6, 12)
            h = random.randint(6, 10)
            x = random.randint(1, self.width - w - 2)
            y = random.randint(1, self.height - h - 2)
            
            new_room = Rect(x, y, w, h)
            
            if not any(new_room.intersects(other) for other in rooms):
                self.create_room(new_room)
                
                if num_rooms > 0:
                    # Connect to previous room
                    prev = rooms[num_rooms - 1]
                    self.create_tunnel_between(prev, new_room)
                
                rooms.append(new_room)
                num_rooms += 1
        
        # Add some random walls for complexity
        self.add_cave_features()
        
        # Place stairs
        last_room = rooms[-1]
        self.tiles[last_room.center[0]][last_room.center[1]] = {
            'blocked': False, 
            'explored': False, 
            'block_sight': False,
            'stairs': True
        }
    
    def create_room(self, room):
        """Carve out a room"""
        for x in range(room.x1 + 1, room.x2):
            for y in range(room.y1 + 1, room.y2):
                self.tiles[x][y] = {
                    'blocked': False, 
                    'explored': False, 
                    'block_sight': False
                }
    
    def create_tunnel_between(self, room1, room2):
        """Connect two rooms with an L-shaped tunnel"""
        x1, y1 = room1.center
        x2, y2 = room2.center
        
        if random.random() < 0.5:
            # Horizontal then vertical
            self.create_h_tunnel(x1, x2, y1)
            self.create_v_tunnel(y1, y2, x2)
        else:
            # Vertical then horizontal
            self.create_v_tunnel(y1, y2, x1)
            self.create_h_tunnel(x1, x2, y2)
    
    def create_h_tunnel(self, x1, x2, y):
        for x in range(min(x1, x2), max(x1, x2) + 1):
            self.tiles[x][y] = {
                'blocked': False, 
                'explored': False, 
                'block_sight': False
            }
    
    def create_v_tunnel(self, y1, y2, x):
        for y in range(min(y1, y2), max(y1, y2) + 1):
            self.tiles[x][y] = {
                'blocked': False, 
                'explored': False, 
                'block_sight': False
            }
    
    def add_cave_features(self):
        """Add cave-like features using cellular automata"""
        for _ in range(3):
            new_tiles = [[cell.copy() for cell in row] for row in self.tiles]
            
            for x in range(1, self.width - 1):
                for y in range(1, self.height - 1):
                    if self.tiles[x][y]['blocked']:
                        continue
                    
                    neighbors = sum(1 for dx in [-1, 0, 1] for dy in [-1, 0, 1] 
                                  if self.tiles[x + dx][y + dy]['blocked'])
                    
                    if neighbors >= 5:
                        new_tiles[x][y]['blocked'] = True
                        new_tiles[x][y]['block_sight'] = True
            
            self.tiles = new_tiles
    
    def walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and not self.tiles[x][y]['blocked']
    
    def is_stairs(self, x, y):
        return self.tiles[x][y].get('stairs', False)

class Rect:
    """Utility class for rectangular rooms"""
    def __init__(self, x, y, w, h):
        self.x1, self.y1 = x, y
        self.x2, self.y2 = x + w, y + h
    
    @property
    def center(self):
        return (self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2
    
    def intersects(self, other):
        return (self.x1 <= other.x2 and self.x2 >= other.x1 and
                self.y1 <= other.y2 and self.y2 >= other.y1)

# ==================== Game State & Main Loop ====================
class GameState(Enum):
    PLAYER_TURN = 1
    ENEMY_TURN = 2
    PLAYER_DEAD = 3
    SHOW_INVENTORY = 4
    DROP_INVENTORY = 5
    TARGETING = 6
    LEVEL_UP = 7

class Game:
    """Main game controller"""
    def __init__(self):
        self.screen = curses.initscr()
        curses.noecho()
        curses.cbreak()
        self.screen.keypad(True)
        curses.curs_set(0)
        
        self.state = GameState.PLAYER_TURN
        self.game_msgs = []
        self.player = self.create_player()
        self.entities = [self.player]
        self.game_map = GameMap(SCREEN_WIDTH, SCREEN_HEIGHT - 7)
        self.fov_recompute = True
        self.fov_radius = 8
        self.dungeon_level = 1
        
        # Populate with items and enemies
        self.place_entities()
    
    def create_player(self):
        """Create player entity"""
        player = Actor(0, 0, '@', curses.color_pair(1), "Player", 
                      PLAYER_MAX_HP, 10, 5, BasicMonsterAI)
        player.faction = Faction.PLAYER
        return player
    
    def place_entities(self):
        """Place enemies and items in the dungeon"""
        num_monsters = random.randint(3, 8)
        num_items = random.randint(2, 6)
        
        for _ in range(num_monsters):
            x, y = self.get_random_location()
            
            if not any(e.x == x and e.y == y for e in self.entities):
                monster_chance = random.random()
                
                if monster_chance < 0.7:
                    # Basic melee enemy
                    enemy = Actor(x, y, 'E', curses.color_pair(2), "Corp Sec Drone", 
                                 random.randint(10, 25), random.randint(3, 8), 
                                 random.randint(1, 3), BasicMonsterAI)
                elif monster_chance < 0.9:
                    # Ranged enemy
                    enemy = Actor(x, y, 'R', curses.color_pair(3), "Syndicate Sniper", 
                                 random.randint(15, 30), random.randint(5, 10), 
                                 random.randint(2, 5), RangedAI)
                else:
                    # Tough enemy
                    enemy = Actor(x, y, 'B', curses.color_pair(4), "Corporate Enforcer", 
                                 random.randint(30, 50), random.randint(8, 12), 
                                 random.randint(5, 8), BasicMonsterAI)
                
                self.entities.append(enemy)
        
        for _ in range(num_items):
            x, y = self.get_random_location()
            
            if not any(e.x == x and e.y == y for e in self.entities):
                item_chance = random.random()
                
                if item_chance < 0.3:
                    # Health pack
                    item = Item(x, y, '!', curses.color_pair(5), "Medkit", 
                               use_function=self.heal, amount=random.randint(10, 25))
                elif item_chance < 0.6:
                    # Attack boost
                    item = Item(x, y, '!', curses.color_pair(6), "Combat Stim", 
                               use_function=self.boost_attack, amount=random.randint(3, 7), 
                               duration=random.randint(5, 10))
                elif item_chance < 0.8:
                    # Equipment
                    equip_type = random.choice(['weapon', 'armor'])
                    if equip_type == 'weapon':
                        item = Item(x, y, '|', curses.color_pair(7), "Plasma Cutter", 
                                   equippable=True, slot='weapon', attack_bonus=random.randint(2, 5))
                    else:
                        item = Item(x, y, '[', curses.color_pair(8), "Riot Vest", 
                                   equippable=True, slot='armor', defense_bonus=random.randint(1, 3))
                else:
                    # Cyberdeck (special ability)
                    abilities = ['teleport', 'scan', 'overload']
                    item = Item(x, y, '?', curses.color_pair(9), 
                               f"Cyberdeck ({random.choice(abilities)})", 
                               use_function=getattr(self, random.choice(abilities)))
                
                self.entities.append(item)
    
    def get_random_location(self):
        """Find a random walkable location"""
        while True:
            x, y = random.randint(1, self.game_map.width - 2), random.randint(1, self.game_map.height - 2)
            if self.game_map.walkable(x, y) and not any(e.x == x and e.y == y for e in self.entities):
                return x, y
    
    # ==================== Game Mechanics ====================
    def heal(self, entity, amount):
        """Heal the entity"""
        if entity.hp == entity.max_hp:
            return "Already at full health"
        
        entity.hp = min(entity.max_hp, entity.hp + amount)
        return f"{entity.name} heals for {amount} HP!"
    
    def boost_attack(self, entity, amount, duration):
        """Temporarily boost attack power"""
        old_attack = entity.attack
        entity.attack += amount
        
        # Would need to implement timed effects for full functionality
        return f"{entity.name} feels stronger! Attack +{amount}"
    
    def teleport(self, entity):
        """Teleport to random location"""
        x, y = self.get_random_location()
        entity.x, entity.y = x, y
        return f"{entity.name} teleports across the network!"
    
    def scan(self, entity):
        """Reveal nearby enemies"""
        radius = 10
        targets = [e for e in self.entities[1:] if 
                  math.sqrt((e.x - entity.x)**2 + (e.y - entity.y)**2) <= radius]
        
        for target in targets:
            self.game_map.tiles[target.x][target.y]['explored'] = True
        
        return f"Scan complete. Located {len(targets)} targets."
    
    def overload(self, entity):
        """Damage all nearby enemies"""
        radius = 5
        targets = [e for e in self.entities[1:] if 
                  math.sqrt((e.x - entity.x)**2 + (e.y - entity.y)**2) <= radius]
        
        results = []
        for target in targets:
            damage = random.randint(10, 20)
            if target.take_damage(damage):
                results.append(f"{target.name} is overloaded for {damage} damage and destroyed!")
                self.entities.remove(target)
            else:
                results.append(f"{target.name} takes {damage} damage from the overload!")
        
        return results if results else "No targets in range for overload."
    
    # ==================== Main Game Loop ====================
    def play(self):
        """Main game loop"""
        try:
            while True:
                self.render()
                
                if self.state == GameState.PLAYER_DEAD:
                    self.message("You flatline... Game Over", curses.color_pair(4))
                    break
                
                if self.state == GameState.PLAYER_TURN:
                    action = self.handle_keys()
                    
                    if action.get('exit'):
                        break
                    
                    if action.get('pickup'):
                        self.pickup_item()
                    
                    if action.get('show_inventory'):
                        self.state = GameState.SHOW_INVENTORY
                    
                    if action.get('drop_inventory'):
                        self.state = GameState.DROP_INVENTORY
                    
                    if action.get('move'):
                        dx, dy = action['move']
                        self.fov_recompute = True
                        
                        if self.game_map.walkable(self.player.x + dx, self.player.y + dy):
                            target = next((e for e in self.entities 
                                         if e.x == self.player.x + dx and 
                                         e.y == self.player.y + dy and 
                                         e.blocks), None)
                            
                            if target:
                                result = self.player.ai.attack(target)
                                self.message(result)
                                
                                if target.hp <= 0:
                                    if target == self.player:
                                        self.state = GameState.PLAYER_DEAD
                                    else:
                                        self.entities.remove(target)
                            else:
                                self.player.move(dx, dy)
                                self.state = GameState.ENEMY_TURN
                    
                    if action.get('wait'):
                        self.state = GameState.ENEMY_TURN
                    
                    if action.get('take_stairs'):
                        for e in self.entities:
                            if (e.x == self.player.x and e.y == self.player.y and 
                                self.game_map.is_stairs(e.x, e.y)):
                                self.next_level()
                                break
                
                elif self.state == GameState.ENEMY_TURN:
                    for entity in self.entities[1:]:  # Skip player
                        if entity.ai:
                            result = entity.ai.take_turn(self.game_map, self.entities)
                            if result:
                                self.message(result)
                    
                    self.state = GameState.PLAYER_TURN
                    self.fov_recompute = True
                
                elif self.state in (GameState.SHOW_INVENTORY, GameState.DROP_INVENTORY):
                    action = self.handle_keys()
                    
                    if action.get('exit'):
                        self.state = GameState.PLAYER_TURN
                    
                    if action.get('inventory_index') is not None:
                        idx = action['inventory_index']
                        
                        if 0 <= idx < len(self.player.inventory):
                            item = self.player.inventory[idx]
                            
                            if self.state == GameState.SHOW_INVENTORY:
                                if item.use_function:
                                    results = item.use_function(self.player)
                                    
                                    if isinstance(results, list):
                                        for msg in results:
                                            self.message(msg)
                                    else:
                                        self.message(results)
                                    
                                    self.player.inventory.remove(item)
                                    self.state = GameState.ENEMY_TURN
                                else:
                                    self.message(f"{item.name} cannot be used")
                            else:
                                # Drop item
                                item.x, item.y = self.player.x, self.player.y
                                self.entities.append(item)
                                self.player.inventory.remove(item)
                                self.message(f"You drop the {item.name}")
                                self.state = GameState.ENEMY_TURN
                
                # Handle other states as needed...
        
        finally:
            curses.nocbreak()
            self.screen.keypad(False)
            curses.echo()
            curses.endwin()
    
    def next_level(self):
        """Descend to next dungeon level"""
        self.message("You take the stairs deeper into the complex...", curses.color_pair(3))
        self.dungeon_level += 1
        self.game_map = GameMap(SCREEN_WIDTH, SCREEN_HEIGHT - 7, self.dungeon_level)
        self.player.x, self.player.y = self.game_map.width // 2, self.game_map.height // 2
        self.fov_recompute = True
        
        # Keep player inventory
        player_inventory = self.player.inventory
        self.entities = [self.player]
        self.place_entities()
        self.player.inventory = player_inventory
    
    def pickup_item(self):
        """Pick up an item at player's position"""
        items = [e for e in self.entities 
                if e.x == self.player.x and e.y == self.player.y and 
                isinstance(e, Item)]
        
        if not items:
            self.message("There is nothing here to pick up")
            return
        
        item = items[0]
        
        if len(self.player.inventory) >= INVENTORY_SIZE:
            self.message(f"Inventory full. Cannot pick up {item.name}")
        else:
            self.entities.remove(item)
            self.player.inventory.append(item)
            self.message(f"You pick up the {item.name}!")
    
    # ==================== Rendering ====================
    def render(self):
        """Draw everything to the screen"""
        self.screen.clear()
        
        # Draw map
        for x in range(self.game_map.width):
            for y in range(self.game_map.height):
                visible = self.is_visible(x, y)
                explored = self.game_map.tiles[x][y]['explored']
                
                if visible:
                    self.game_map.tiles[x][y]['explored'] = True
                    
                    if self.game_map.tiles[x][y]['blocked']:
                        self.draw(x, y, '#', curses.color_pair(8))
                    else:
                        self.draw(x, y, '.', curses.color_pair(7))
                elif explored:
                    if self.game_map.tiles[x][y]['blocked']:
                        self.draw(x, y, '#', curses.color_pair(8) | curses.A_DIM)
                    else:
                        self.draw(x, y, '.', curses.color_pair(7) | curses.A_DIM)
        
        # Draw entities
        for entity in sorted(self.entities, key=lambda e: e.type.value):
            if self.is_visible(entity.x, entity.y):
                self.draw(entity.x, entity.y, entity.char, entity.color)
        
        # Draw UI
        self.draw_ui()
        
        self.screen.refresh()
    
    def draw(self, x, y, char, color):
        """Draw a character at position with color"""
        if 0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT - 7:
            self.screen.addch(y, x, char, color)
    
    def draw_ui(self):
        """Draw the status bar and message log"""
        # Health bar
        hp_bar_width = 20
        hp_filled = int((self.player.hp / self.player.max_hp) * hp_bar_width)
        hp_bar = f"HP: [{'#' * hp_filled}{' ' * (hp_bar_width - hp_filled)}] {self.player.hp}/{self.player.max_hp}"
        self.screen.addstr(SCREEN_HEIGHT - 7, 0, hp_bar, curses.color_pair(1))
        
        # Dungeon level
        level_str = f"Depth: {self.dungeon_level}"
        self.screen.addstr(SCREEN_HEIGHT - 7, 30, level_str)
        
        # Equipment
        weapon = next((item for item in self.player.inventory 
                      if hasattr(item, 'equippable') and item.equippable and 
                      item.slot == 'weapon'), None)
        armor = next((item for item in self.player.inventory 
                     if hasattr(item, 'equippable') and item.equippable and 
                     item.slot == 'armor'), None)
        
        weapon_str = weapon.name if weapon else "Fists"
        armor_str = armor.name if armor else "None"
        
        self.screen.addstr(SCREEN_HEIGHT - 6, 0, f"Weapon: {weapon_str}")
        self.screen.addstr(SCREEN_HEIGHT - 6, 30, f"Armor: {armor_str}")
        
        # Messages
        for i, msg in enumerate(self.game_msgs[-6:]):
            self.screen.addstr(SCREEN_HEIGHT - 5 + i, 0, msg['text'], msg['color'])
        
        # Inventory/help
        if self.state == GameState.SHOW_INVENTORY:
            self.draw_inventory("Press the key next to an item to use it, or ESC to cancel")
        elif self.state == GameState.DROP_INVENTORY:
            self.draw_inventory("Press the key next to an item to drop it, or ESC to cancel")
        else:
            help_str = "Move: Arrow Keys | Pickup: g | Inventory: i | Drop: d | Stairs: > | Quit: q"
            self.screen.addstr(SCREEN_HEIGHT - 1, 0, help_str)
    
    def draw_inventory(self, header):
        """Show inventory menu"""
        if len(self.player.inventory) == 0:
            options = ["Inventory is empty"]
        else:
            options = [f"{chr(97 + i)}. {item.name}" 
                      for i, item in enumerate(self.player.inventory)]
        
        y = SCREEN_HEIGHT - 5 - len(options)
        self.screen.addstr(y, 0, header)
        
        for i, text in enumerate(options):
            self.screen.addstr(y + 1 + i, 0, text)
    
    def is_visible(self, x, y):
        """Check if a tile is in player's FOV"""
        # Simplified FOV - would use shadowcasting in a full implementation
        return math.sqrt((x - self.player.x)**2 + (y - self.player.y)**2) <= self.fov_radius
    
    # ==================== Input Handling ====================
    def handle_keys(self):
        """Handle player input"""
        key = self.screen.getch()
        
        if self.state in (GameState.SHOW_INVENTORY, GameState.DROP_INVENTORY):
            if key == 27:  # ESC
                return {'exit': True}
            elif 97 <= key <= 122:  # a-z
                return {'inventory_index': key - 97}
        
        actions = {
            curses.KEY_UP: {'move': (0, -1)},
            curses.KEY_DOWN: {'move': (0, 1)},
            curses.KEY_LEFT: {'move': (-1, 0)},
            curses.KEY_RIGHT: {'move': (1, 0)},
            ord('g'): {'pickup': True},
            ord('i'): {'show_inventory': True},
            ord('d'): {'drop_inventory': True},
            ord('.'): {'take_stairs': True},
            ord(' '): {'wait': True},
            ord('q'): {'exit': True}
        }
        
        return actions.get(key, {})
    
    def message(self, text, color=curses.color_pair(1)):
        """Add a message to the log"""
        if isinstance(text, list):
            for msg in text:
                self.game_msgs.append({'text': msg, 'color': color})
        else:
            self.game_msgs.append({'text': text, 'color': color})
        
        # Keep message log from growing too large
        if len(self.game_msgs) > 100:
            self.game_msgs.pop(0)

# ==================== Main Execution ====================
if __name__ == "__main__":
    # Initialize curses colors
    curses.wrapper(lambda stdscr: Game().play())
    curses.start_color()
    curses.init_pair(1, curses.COLOR_WHITE, curses.COLOR_BLACK)  # Player
    curses.init_pair(2, curses.COLOR_RED, curses.COLOR_BLACK)    # Basic enemy
    curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK) # Ranged enemy
    curses.init_pair(4, curses.COLOR_MAGENTA, curses.COLOR_BLACK) # Tough enemy
    curses.init_pair(5, curses.COLOR_GREEN, curses.COLOR_BLACK)  # Health items
    curses.init_pair(6, curses.COLOR_CYAN, curses.COLOR_BLACK)   # Boost items
    curses.init_pair(7, curses.COLOR_BLUE, curses.COLOR_BLACK)   # Weapons
    curses.init_pair(8, curses.COLOR_WHITE, curses.COLOR_BLACK)  # Armor
    curses.init_pair(9, curses.COLOR_YELLOW, curses.COLOR_BLACK) # Special items
    
    # Start game
    game = Game()
    game.play()