# --- RAM-safe MobileNetV2 training patch for Colab (FIXED) ---

import tensorflow as tf
import os

# Clear any previous sessions
tf.keras.backend.clear_session()

# Memory configuration for GPU
os.environ['TF_FORCE_GPU_ALLOW_GROWTH'] = 'true'
gpus = tf.config.experimental.list_physical_devices('GPU')
if gpus:
    try:
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
    except RuntimeError as e:
        print(e)

# OPTIONAL: Mixed precision (comment out if causing issues)
# from tensorflow.keras import mixed_precision
# mixed_precision.set_global_policy("mixed_float16")

# Tunables for memory (more conservative settings)
IMG_SIZE = (160, 160)  # Smaller images to save memory
BATCH_SIZE = 8  # Smaller batch size
EPOCHS_HEAD = 5
EPOCHS_FINE = 10
AUTOTUNE = tf.data.AUTOTUNE

# Safe dataset rebatching
try:
    # Check if datasets exist
    sample_batch = next(iter(train_ds.take(1)))
    current_batch_size = sample_batch[0].shape[0]
    print(f"Current batch size: {current_batch_size}")
    
    # Only rebatch if necessary
    if current_batch_size != BATCH_SIZE:
        print(f"Rebatching from {current_batch_size} to {BATCH_SIZE}")
        train_ds = train_ds.unbatch().batch(BATCH_SIZE, drop_remainder=True)
        val_ds = val_ds.unbatch().batch(BATCH_SIZE, drop_remainder=True)
    else:
        print("Batch size already correct")
        
except (NameError, tf.errors.InvalidArgumentError, StopIteration):
    print("Error with existing datasets - please check your dataset creation code")
    # Uncomment and modify these lines to create datasets from directories:
    # train_ds = tf.keras.utils.image_dataset_from_directory(
    #     "path/to/train", image_size=IMG_SIZE, batch_size=BATCH_SIZE, 
    #     label_mode="categorical")
    # val_ds = tf.keras.utils.image_dataset_from_directory(
    #     "path/to/val", image_size=IMG_SIZE, batch_size=BATCH_SIZE, 
    #     label_mode="categorical")

# Memory-efficient data pipeline (no caching for large datasets)
train_ds = train_ds.shuffle(1000).prefetch(AUTOTUNE)
val_ds = val_ds.prefetch(AUTOTUNE)

# Infer number of classes
try:
    NUM_CLASSES = NUM_CLASSES
except NameError:
    class_names = None
    if hasattr(train_ds, "class_names"):
        class_names = train_ds.class_names
    
    if class_names is None:
        for _images, _labels in train_ds.take(1):
            NUM_CLASSES = int(_labels.shape[-1])
            break
    else:
        NUM_CLASSES = len(class_names)

print(f"Number of classes: {NUM_CLASSES}")

# Model architecture
data_augmentation = tf.keras.Sequential([
    tf.keras.layers.RandomFlip("horizontal"),
    tf.keras.layers.RandomRotation(0.1),
    tf.keras.layers.RandomZoom(0.1),
], name="augmentation")

preprocess = tf.keras.applications.mobilenet_v2.preprocess_input

inputs = tf.keras.Input(shape=(*IMG_SIZE, 3), name="input")
x = data_augmentation(inputs)
x = tf.keras.layers.Lambda(preprocess, name="preprocess")(x)

base_model = tf.keras.applications.MobileNetV2(
    input_shape=(*IMG_SIZE, 3), include_top=False, weights="imagenet"
)
base_model.trainable = False

x = base_model(x, training=False)
x = tf.keras.layers.GlobalAveragePooling2D()(x)
x = tf.keras.layers.Dropout(0.2)(x)

# Output layer (float32 for numerical stability)
outputs = tf.keras.layers.Dense(NUM_CLASSES, activation="softmax", dtype="float32")(x)

model = tf.keras.Model(inputs, outputs, name="plant_disease_mobilenetv2_fixed")

# Compile model
model.compile(
    optimizer=tf.keras.optimizers.Adam(1e-3),
    loss="categorical_crossentropy",
    metrics=["accuracy"],
)

# Callbacks
ckpt = tf.keras.callbacks.ModelCheckpoint(
    "best_head.keras", monitor="val_accuracy", save_best_only=True, verbose=1
)
early = tf.keras.callbacks.EarlyStopping(
    monitor="val_accuracy", patience=3, restore_best_weights=True  # Reduced patience
)
rlrop = tf.keras.callbacks.ReduceLROnPlateau(
    monitor="val_loss", factor=0.5, patience=2, verbose=1, min_lr=1e-7
)

print(model.summary())

# Train the head only
print("🚀 Starting head training...")
try:
    history_head = model.fit(
        train_ds, 
        validation_data=val_ds,
        epochs=EPOCHS_HEAD, 
        callbacks=[ckpt, early, rlrop],
        verbose=1
    )
    print("✅ Head training completed successfully!")
    
    # Optional fine-tuning (skip if memory is tight)
    print("🔧 Starting fine-tuning...")
    UNFREEZE_AT = 120  # More conservative - unfreeze fewer layers
    
    for layer in base_model.layers[:UNFREEZE_AT]:
        layer.trainable = False
    for layer in base_model.layers[UNFREEZE_AT:]:
        layer.trainable = True
    
    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-5),  # Even smaller LR
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )
    
    ckpt_ft = tf.keras.callbacks.ModelCheckpoint(
        "best_finetune.keras", monitor="val_accuracy", save_best_only=True, verbose=1
    )
    
    history_fine = model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=EPOCHS_FINE,
        callbacks=[ckpt_ft, early, rlrop],
        verbose=1
    )
    
    print("✅ Fine-tuning completed successfully!")
    
except Exception as e:
    print(f"❌ Training error: {str(e)}")
    print("Try reducing BATCH_SIZE further or using smaller IMG_SIZE")

print("✅ Training complete. Best weights saved as best_head.keras / best_finetune.keras")