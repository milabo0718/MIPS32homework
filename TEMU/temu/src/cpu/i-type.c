#include "helper.h"
#include "monitor.h"
#include "reg.h"

extern uint32_t instr;
extern char assembly[80];

/* Keep the raw 16-bit field for logical operations and disassembly. */
static void decode_imm_type(uint32_t instr) {

	op_src1->type = OP_TYPE_REG;
	op_src1->reg = (instr & RS_MASK) >> (RT_SIZE + IMM_SIZE);
	op_src1->val = reg_w(op_src1->reg);
	
	op_src2->type = OP_TYPE_IMM;
	op_src2->imm = instr & IMM_MASK;
	op_src2->val = op_src2->imm;

	op_dest->type = OP_TYPE_REG;
	op_dest->reg = (instr & RT_MASK) >> (IMM_SIZE);
}

make_helper(lui) {

	decode_imm_type(instr);
	reg_write(op_dest->reg, op_src2->val << 16);
	print_asm("lui   %s,   0x%04x", REG_NAME(op_dest->reg), op_src2->imm);
}

make_helper(ori) {

	decode_imm_type(instr);
	reg_write(op_dest->reg, op_src1->val | op_src2->val);
	print_asm("ori   %s,   %s,   0x%04x", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), op_src2->imm);
}

make_helper(andi) {
	decode_imm_type(instr);
	reg_write(op_dest->reg, op_src1->val & op_src2->val);
	print_asm("andi  %s,   %s,   0x%04x", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), op_src2->imm);
}

make_helper(addiu) {
	decode_imm_type(instr);
	int32_t offset = (int16_t)op_src2->imm;
	reg_write(op_dest->reg, op_src1->val + (uint32_t)offset);
	print_asm("addiu %s,   %s,   %d", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), offset);
}

