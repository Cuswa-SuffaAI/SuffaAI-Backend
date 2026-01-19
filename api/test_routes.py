from flask import Blueprint, jsonify, request

# In-memory store for demonstration
customers = []
customer_id_counter = 1

test_routes = Blueprint('test_routes', __name__)

@test_routes.route('/api/customers', methods=['GET'])
def list_customers():
    """
    ---
    get:
      summary: List all customers
      responses:
        200:
          description: A list of customers
    """
    return jsonify(customers)

@test_routes.route('/api/customers/<int:customer_id>', methods=['GET'])
def get_customer(customer_id):
    """
    ---
    get:
      summary: Get a customer by ID
      parameters:
        - in: path
          name: customer_id
          required: true
          schema:
            type: integer
      responses:
        200:
          description: Customer found
        404:
          description: Customer not found
    """
    for c in customers:
        if c['id'] == customer_id:
            return jsonify(c)
    return jsonify({'error': 'Customer not found'}), 404

@test_routes.route('/api/customers', methods=['POST'])
def create_customer():
    """
    ---
    post:
      summary: Create a new customer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        201:
          description: Customer created
    """
    global customer_id_counter
    data = request.json
    data['id'] = customer_id_counter
    customer_id_counter += 1
    customers.append(data)
    return jsonify(data), 201

@test_routes.route('/api/customers/<int:customer_id>', methods=['PUT'])
def update_customer(customer_id):
    """
    ---
    put:
      summary: Update a customer by ID
      parameters:
        - in: path
          name: customer_id
          required: true
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        200:
          description: Customer updated
        404:
          description: Customer not found
    """
    data = request.json
    for c in customers:
        if c['id'] == customer_id:
            c.update(data)
            c['id'] = customer_id  # Ensure ID is not overwritten
            return jsonify(c)
    return jsonify({'error': 'Customer not found'}), 404

@test_routes.route('/api/customers/<int:customer_id>', methods=['DELETE'])
def delete_customer(customer_id):
    """
    ---
    delete:
      summary: Delete a customer by ID
      parameters:
        - in: path
          name: customer_id
          required: true
          schema:
            type: integer
      responses:
        204:
          description: Customer deleted
        404:
          description: Customer not found
    """
    global customers
    for c in customers:
        if c['id'] == customer_id:
            customers = [x for x in customers if x['id'] != customer_id]
            return '', 204
    return jsonify({'error': 'Customer not found'}), 404

@test_routes.route('/api/customers/search', methods=['GET'])
def search_customers():
    """
    ---
    get:
      summary: Search customers by name
      parameters:
        - in: query
          name: name
          schema:
            type: string
      responses:
        200:
          description: List of matching customers
    """
    name = request.args.get('name', '')
    results = [c for c in customers if name.lower() in c.get('name', '').lower()]
    return jsonify(results)

@test_routes.route('/api/customers/bulk', methods=['POST'])
def bulk_create_customers():
    """
    ---
    post:
      summary: Bulk create customers
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: array
              items:
                type: object
      responses:
        201:
          description: Customers created
    """
    global customer_id_counter
    data = request.json
    created = []
    for entry in data:
        entry['id'] = customer_id_counter
        customer_id_counter += 1
        customers.append(entry)
        created.append(entry)
    return jsonify(created), 201

@test_routes.route('/api/customers/bulk', methods=['DELETE'])
def bulk_delete_customers():
    """
    ---
    delete:
      summary: Bulk delete customers by IDs
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                ids:
                  type: array
                  items:
                    type: integer
      responses:
        204:
          description: Customers deleted
    """
    global customers
    ids = request.json.get('ids', [])
    customers = [c for c in customers if c['id'] not in ids]
    return '', 204

@test_routes.route('/api/customers/<int:customer_id>', methods=['PATCH'])
def partial_update_customer(customer_id):
    """
    ---
    patch:
      summary: Partially update a customer by ID
      parameters:
        - in: path
          name: customer_id
          required: true
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        200:
          description: Customer updated
        404:
          description: Customer not found
    """
    data = request.json
    for c in customers:
        if c['id'] == customer_id:
            c.update(data)
            c['id'] = customer_id
            return jsonify(c)
    return jsonify({'error': 'Customer not found'}), 404

@test_routes.route('/api/customers/count', methods=['GET'])
def customer_count():
    """
    ---
    get:
      summary: Get total number of customers
      responses:
        200:
          description: Customer count
    """
    return jsonify({'count': len(customers)}) 

#########################################################
    #ENTITIES AND FIELDS DUMMY DATA POST SCRIPT
########################################################
    # In-memory store for demo entities and fields
entities = []
fields = {}

# POST /v1/entities: Add new entity
@test_routes.route('/v1/entities', methods=['POST'])
def add_entity():
  data = request.get_json()
  entity_id = len(entities) + 1
  entity = {
    "id": entity_id,
    "name": data.get("name"),
    "description": data.get("description", "")
  }
  entities.append(entity)
  fields[entity_id] = []
  return jsonify(entity), 201

# POST /v1/entities/<entity_id>/fields: Add field to entity
@test_routes.route('/v1/entities/<int:entity_id>/fields', methods=['POST'])
def add_field(entity_id):
  data = request.get_json()
  field = {
    "name": data.get("name"),
    "type": data.get("type"),
    "options": data.get("options", {})
  }
  if entity_id not in fields:
    return jsonify({"error": "Entity not found"}), 404
  fields[entity_id].append(field)
  return jsonify(field), 201

# GET /v1/entities: List all entities
@test_routes.route('/v1/entities', methods=['GET'])
def list_entities():
  return jsonify(entities)

# GET /v1/entities/<entity_id>/fields: List fields for an entity
@test_routes.route('/v1/entities/<int:entity_id>/fields', methods=['GET'])
def list_fields(entity_id):
  return jsonify(fields.get(entity_id, []))